package dev.structurelab;

import com.google.gson.*;
import com.mojang.blaze3d.platform.NativeImage;
import net.minecraft.client.*;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.util.Mth;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.chunk.status.ChunkStatus;
import net.minecraft.world.phys.*;
import net.neoforged.api.distmarker.Dist;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.client.event.ClientTickEvent;
import net.neoforged.neoforge.client.event.RenderFrameEvent;
import net.neoforged.neoforge.client.event.ViewportEvent;
import java.nio.file.*;
import java.util.concurrent.*;

/**
 * Interactive camera: one synchronous frame per request, from a pose the agent steers.
 * Poses are eye positions relative to the structure origin. All session state is touched on the render thread only,
 * except the volatile fields read by state().
 */
@EventBusSubscriber(modid="structurelab",value=Dist.CLIENT)
public final class LiveCamera {
    /** Eye position relative to the structure origin, yaw/pitch in Minecraft degrees, vertical FOV in degrees. */
    record Pose(double x,double y,double z,float yaw,float pitch,double fov){
        Vec3 eye(){return new Vec3(x+LabSession.ORIGIN.getX(),y+LabSession.ORIGIN.getY(),z+LabSession.ORIGIN.getZ());}
        JsonObject json(){
            JsonObject j=new JsonObject();j.add("pos",LabBridge.GSON.toJsonTree(new double[]{x,y,z}));j.addProperty("yaw",yaw);j.addProperty("pitch",pitch);j.addProperty("fov",fov);
            Vec3 f=forward(yaw,pitch);j.add("forward",LabBridge.GSON.toJsonTree(new double[]{f.x,f.y,f.z}));return j;
        }
    }
    private static final class Request {
        final JsonObject body;final CompletableFuture<JsonObject> future=new CompletableFuture<>();
        final long started=System.nanoTime(),timeoutNanos;
        Pose target;CompletableFuture<?> move;boolean far,writing,own;int needed,stable,frames,width;boolean hiRes;
        Request(JsonObject body,long timeoutNanos){this.body=body;this.timeoutNanos=timeoutNanos;}
    }
    /** Requested vertical FOV applied exactly by the ComputeFov hook, for live frames and batch captures. NaN when inactive. */
    static volatile double requestedFov=Double.NaN;
    /** Set after world edits (patches, placements) so the next frame waits longer for section rebuilds. */
    static volatile boolean worldChanged;
    private static volatile Pose pose;
    private static volatile boolean session;
    private static volatile long lastUsed,frameCount;
    private static volatile String lastFrame;
    private static volatile double aspect=16/9.0;
    private static Request pending;
    private static boolean oldPause,oldHidden,oldBob,firstShot;
    private static int oldWidth,oldHeight,oldDistance;
    private static CameraType oldCamera;
    private static final long IDLE_NANOS=120_000_000_000L;
    private static final int RING=64;

    static Vec3 forward(float yaw,float pitch){
        double y=Math.toRadians(yaw),p=Math.toRadians(pitch);
        return new Vec3(-Math.sin(y)*Math.cos(p),-Math.sin(p),Math.cos(y)*Math.cos(p));
    }
    private static double number(JsonObject o,String key,double fallback,double min,double max){
        if(!o.has(key)||o.get(key).isJsonNull())return fallback;
        double v=o.get(key).getAsDouble();
        if(!Double.isFinite(v)||v<min||v>max)throw new IllegalArgumentException("'"+key+"' must be between "+min+" and "+max);
        return v;
    }

    /** Blocking: moves the camera, waits until the view is render-ready, and returns frame metadata. */
    public static JsonObject shoot(JsonObject request)throws Exception {
        if(!LabSession.isLab())throw new IllegalStateException("Open a Structure Lab world before using the camera");
        double timeout=number(request,"timeout",20,1,60);
        LabBridge.acquire("using the camera");
        Request r=new Request(request,(long)(timeout*1e9));
        r.future.whenComplete((ignored,error)->LabBridge.release());
        Minecraft.getInstance().execute(()->start(r));
        try{return r.future.get((long)timeout+10,TimeUnit.SECONDS);}
        catch(TimeoutException e){r.future.completeExceptionally(new TimeoutException("Camera frame timed out"));throw e;}
        catch(ExecutionException e){throw e.getCause() instanceof Exception cause?cause:e;}
    }
    private static void start(Request r){
        Minecraft mc=Minecraft.getInstance();
        try{
            if(pending!=null&&!pending.future.isDone())throw new IllegalStateException("A camera frame is already pending");
            if(mc.level==null||mc.player==null||!LabSession.isLab())throw new IllegalStateException("Client lab world not ready");
            JsonObject b=r.body;
            r.width=(int)number(b,"width",1024,256,1920);r.hiRes=b.has("hi_res")&&b.get("hi_res").getAsBoolean();
            Pose from=pose!=null?pose:defaultPose();
            double x=from.x,y=from.y,z=from.z;float yaw=from.yaw,pitch=from.pitch;double fov=from.fov;
            if(b.has("pos")&&!b.get("pos").isJsonNull()){
                JsonArray p=b.getAsJsonArray("pos");if(p.size()!=3)throw new IllegalArgumentException("'pos' must be [x,y,z]");
                double[] v=new double[3];
                for(int i=0;i<3;i++){v[i]=p.get(i).getAsDouble();if(!Double.isFinite(v[i]))throw new IllegalArgumentException("Camera coordinates must be finite");}
                x=v[0];y=v[1];z=v[2];
            }
            yaw=(float)number(b,"yaw",yaw,-1e6,1e6);pitch=(float)number(b,"pitch",pitch,-1e6,1e6);fov=number(b,"fov",fov,30,110);
            // Translation uses the heading before this request's rotation deltas.
            double forward=number(b,"forward",0,-4096,4096),right=number(b,"right",0,-4096,4096),up=number(b,"up",0,-4096,4096);
            double h=Math.toRadians(yaw);
            x+=-Math.sin(h)*forward-Math.cos(h)*right;z+=Math.cos(h)*forward-Math.sin(h)*right;y+=up;
            yaw+=(float)number(b,"yaw_delta",0,-3600,3600);pitch+=(float)number(b,"pitch_delta",0,-360,360);
            if(Math.abs(x)>2048||Math.abs(y)>2048||Math.abs(z)>2048)throw new IllegalArgumentException("Camera must stay within 2048 blocks of the structure origin");
            Pose target=new Pose(x,y,z,Mth.wrapDegrees(yaw),Mth.clamp(pitch,-90f,90f),fov);

            boolean distanceChanged=false;
            if(!session)begin();
            if(b.has("render_distance")&&!b.get("render_distance").isJsonNull()){
                int distance=(int)number(b,"render_distance",0,2,32);
                if(distance!=mc.options.renderDistance().get()){mc.options.renderDistance().set(distance);distanceChanged=true;}
            }
            Pose current=pose;
            r.far=firstShot||distanceChanged||worldChanged||current==null||target.eye().distanceTo(current.eye())>48;
            r.needed=r.far?8:3;r.target=target;
            firstShot=false;worldChanged=false;lastUsed=System.nanoTime();
            mc.setScreen(null);requestedFov=fov;
            // player_view: what the player sees from where they are (seated in a vehicle, say), turned to yaw/pitch.
            r.own=b.has("player_view")&&b.get("player_view").getAsBoolean();
            if(r.own){
                mc.setCameraEntity(mc.player);
                mc.player.setYRot(target.yaw);mc.player.setXRot(target.pitch);mc.player.yRotO=target.yaw;mc.player.xRotO=target.pitch;
                r.needed=Math.max(r.needed,5);r.move=CompletableFuture.completedFuture(null);pending=r;return;
            }
            if(mc.player.isPassenger()){
                // Moving the player would pull them out of the seat: look through a client-only marker instead.
                var eye=new net.minecraft.world.entity.Marker(net.minecraft.world.entity.EntityType.MARKER,mc.level);
                Vec3 at=target.eye();eye.moveTo(at.x,at.y,at.z,target.yaw,target.pitch);
                eye.xo=eye.xOld=at.x;eye.yo=eye.yOld=at.y;eye.zo=eye.zOld=at.z;eye.yRotO=target.yaw;eye.xRotO=target.pitch;
                mc.setCameraEntity(eye);r.move=CompletableFuture.completedFuture(null);pending=r;return;
            }
            mc.setCameraEntity(mc.player);
            JsonObject view=new JsonObject();
            view.add("position",LabBridge.GSON.toJsonTree(new double[]{x,target.y-1.62,z}));view.addProperty("eye_height",1.62);
            view.addProperty("yaw",target.yaw);view.addProperty("pitch",target.pitch);
            var server=LabSession.server;
            r.move=server.submit(()->{if(server!=LabSession.server)throw new IllegalStateException("Lab world changed");LabSession.move(view);});
            pending=r;
        }catch(Exception e){r.future.completeExceptionally(e);}
    }
    private static Pose defaultPose(){
        LabBridge.Job j=LabBridge.job;
        if(j!=null&&!j.views.isEmpty()){
            JsonObject v=j.views.get(0).getAsJsonObject();JsonArray p=v.getAsJsonArray("position");
            return new Pose(p.get(0).getAsDouble(),p.get(1).getAsDouble()+v.get("eye_height").getAsDouble(),p.get(2).getAsDouble(),
                    v.get("yaw").getAsFloat(),v.get("pitch").getAsFloat(),v.get("fov").getAsDouble());
        }
        return new Pose(-8,8.62,-8,-45,25,70);
    }
    private static void begin(){
        Minecraft mc=Minecraft.getInstance();
        oldPause=mc.options.pauseOnLostFocus;oldHidden=mc.options.hideGui;oldBob=mc.options.bobView().get();oldCamera=mc.options.getCameraType();
        oldDistance=mc.options.renderDistance().get();oldWidth=mc.getWindow().getWidth();oldHeight=mc.getWindow().getHeight();
        mc.options.pauseOnLostFocus=false;mc.options.hideGui=true;mc.options.bobView().set(false);mc.options.setCameraType(CameraType.FIRST_PERSON);
        if(!mc.getWindow().isFullscreen())mc.getWindow().setWindowed(1920,1080);
        session=true;firstShot=true;
    }
    /** Restore the player's options. Called on release, when a batch capture begins, when idle, or when the world closes. */
    static void endSession(){
        Request r=pending;pending=null;
        if(r!=null&&!r.future.isDone())r.future.completeExceptionally(new CancellationException("Camera session ended"));
        if(!session)return;
        Minecraft mc=Minecraft.getInstance();
        if(mc.player!=null)mc.setCameraEntity(mc.player);
        mc.options.pauseOnLostFocus=oldPause;mc.options.hideGui=oldHidden;mc.options.bobView().set(oldBob);mc.options.setCameraType(oldCamera);mc.options.renderDistance().set(oldDistance);
        if(!mc.getWindow().isFullscreen())mc.getWindow().setWindowed(oldWidth,oldHeight);
        session=false;requestedFov=Double.NaN;
    }

    @SubscribeEvent public static void rendered(RenderFrameEvent.Post event){
        Request r=pending;
        if(r==null||r.writing)return;
        if(r.future.isDone()){pending=null;return;}
        Minecraft mc=Minecraft.getInstance();
        try{
            if(mc.level==null||mc.player==null||!LabSession.isLab())throw new IllegalStateException("Lab disconnected during camera frame");
            long elapsed=System.nanoTime()-r.started;
            if(elapsed>r.timeoutNanos)throw new TimeoutException("View did not become render-ready in time (stable "+r.stable+"/"+r.needed+" frames)");
            if(!r.move.isDone())return;r.move.join();
            r.frames++;
            Camera camera=mc.gameRenderer.getMainCamera();Vec3 eye=r.target.eye();
            boolean ready=mc.screen==null&&(r.own||camera.getPosition().distanceToSqr(eye)<0.04
                    &&Math.abs(Mth.wrapDegrees(camera.getYRot()-r.target.yaw))<0.5&&Math.abs(camera.getXRot()-r.target.pitch)<0.5)
                    &&mc.levelRenderer.hasRenderedAllSections()&&!mc.level.getChunkSource().getLightEngine().hasLightWork();
            BlockPos block=BlockPos.containing(eye);
            for(int x=-2;x<=2;x++)for(int z=-2;z<=2;z++)ready&=mc.level.getChunkSource().getChunk((block.getX()>>4)+x,(block.getZ()>>4)+z,ChunkStatus.FULL,false)!=null;
            r.stable=ready?r.stable+1:0;
            if(r.stable<r.needed||(r.far&&elapsed<250_000_000L))return;
            capture(r,elapsed);
        }catch(Exception e){pending=null;r.future.completeExceptionally(e);}
    }
    private static void capture(Request r,long elapsed)throws Exception {
        Minecraft mc=Minecraft.getInstance();
        var framebuffer=mc.getMainRenderTarget();
        aspect=framebuffer.width/(double)framebuffer.height;
        Pose shot=r.target;pose=shot;
        JsonObject meta=new JsonObject();
        meta.add("pose",shot.json());meta.add("crosshair",ray(shot.eye(),forward(shot.yaw,shot.pitch)));
        meta.addProperty("frames_waited",r.frames);meta.addProperty("elapsed_ms",elapsed/1_000_000);meta.addProperty("far",r.far);
        long n=++frameCount;meta.addProperty("sequence",n);
        Path file=LabBridge.root.resolve("live").resolve("frame-"+(n%RING)+".png");
        NativeImage image=Screenshot.takeScreenshot(framebuffer);
        int w=r.hiRes?image.getWidth():Math.min(r.width,image.getWidth()),h=Math.max(1,(int)Math.round(w*(double)image.getHeight()/image.getWidth()));
        r.writing=true;
        CompletableFuture.runAsync(()->{
            try(image){
                Files.createDirectories(file.getParent());
                if(w==image.getWidth())image.writeToFile(file);
                else try(NativeImage scaled=new NativeImage(w,h,false)){image.resizeSubRectTo(0,0,image.getWidth(),image.getHeight(),scaled);scaled.writeToFile(file);}
                meta.addProperty("file",file.toString());meta.addProperty("width",w);meta.addProperty("height",h);
                meta.add("framebuffer",LabBridge.GSON.toJsonTree(new int[]{image.getWidth(),image.getHeight()}));
                lastFrame=file.toString();lastUsed=System.nanoTime();
                r.future.complete(meta);
            }catch(Exception e){r.future.completeExceptionally(e);}
            // A seated player gets their own eyes back, or the client would stop sending where they look.
            mc.execute(()->{if(pending==r)pending=null;if(mc.player!=null&&mc.player.isPassenger())mc.setCameraEntity(mc.player);});
        });
    }
    /** Client-side block raycast from a world-space eye. Render thread only. */
    private static JsonObject ray(Vec3 eye,Vec3 direction){
        Minecraft mc=Minecraft.getInstance();
        Vec3 from=eye,end=eye.add(direction.scale(512));BlockHitResult hit;int skipped=0;
        // Report what the image shows: step through blocks that do not render (barriers, structure voids).
        while(true){
            hit=mc.level.clip(new ClipContext(from,end,ClipContext.Block.OUTLINE,ClipContext.Fluid.NONE,mc.player));
            if(hit.getType()!=HitResult.Type.BLOCK||mc.level.getBlockState(hit.getBlockPos()).getRenderShape()!=net.minecraft.world.level.block.RenderShape.INVISIBLE||skipped>=64)break;
            from=hit.getLocation().add(direction.scale(0.01));skipped++;
        }
        JsonObject out=new JsonObject();
        boolean found=hit.getType()==HitResult.Type.BLOCK;out.addProperty("hit",found);
        if(skipped>0)out.addProperty("invisible_skipped",skipped);
        if(!found)return out;
        BlockPos p=hit.getBlockPos().subtract(LabSession.ORIGIN);var state=mc.level.getBlockState(hit.getBlockPos());
        out.add("pos",LabBridge.GSON.toJsonTree(new int[]{p.getX(),p.getY(),p.getZ()}));
        out.addProperty("block",BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString());out.addProperty("state",state.toString());
        out.addProperty("face",hit.getDirection().getSerializedName());out.addProperty("distance",hit.getLocation().distanceTo(eye));
        return out;
    }
    /** Map normalized image points [u,v] (0..1, origin top-left) of the last frame to the blocks under them. */
    public static JsonObject pick(JsonObject request)throws Exception {
        JsonArray points=request.getAsJsonArray("points");
        if(points==null||points.isEmpty()||points.size()>64)throw new IllegalArgumentException("Provide 1 to 64 [u,v] points");
        double[][] uv=new double[points.size()][];
        for(int i=0;i<uv.length;i++){
            JsonArray p=points.get(i).getAsJsonArray();if(p.size()!=2)throw new IllegalArgumentException("Each point is [u,v]");
            double u=p.get(0).getAsDouble(),v=p.get(1).getAsDouble();
            if(!(u>=0&&u<=1&&v>=0&&v<=1))throw new IllegalArgumentException("u and v must be between 0 and 1");
            uv[i]=new double[]{u,v};
        }
        Pose at=pose;if(at==null)throw new IllegalStateException("Take a camera frame first");
        return Minecraft.getInstance().submit(()->{
            if(Minecraft.getInstance().level==null)throw new IllegalStateException("No client world");
            Vec3 f=forward(at.yaw,at.pitch),right=new Vec3(-Math.cos(Math.toRadians(at.yaw)),0,-Math.sin(Math.toRadians(at.yaw))),up=right.cross(f);
            double t=Math.tan(Math.toRadians(at.fov)/2);
            JsonArray hits=new JsonArray();
            for(double[] p:uv){
                Vec3 dir=f.add(right.scale((2*p[0]-1)*t*aspect)).add(up.scale((1-2*p[1])*t)).normalize();
                JsonObject hit=ray(at.eye(),dir);hit.add("uv",LabBridge.GSON.toJsonTree(p));hits.add(hit);
            }
            JsonObject out=new JsonObject();out.add("pose",at.json());out.addProperty("aspect",aspect);out.add("hits",hits);return out;
        }).get(30,TimeUnit.SECONDS);
    }
    public static JsonObject state(){
        JsonObject out=new JsonObject();Pose p=pose;
        out.addProperty("session",session);out.add("pose",p==null?JsonNull.INSTANCE:p.json());out.addProperty("frames",frameCount);
        out.addProperty("last_frame",lastFrame);out.addProperty("aspect",aspect);
        if(session)out.addProperty("idle_seconds",(System.nanoTime()-lastUsed)/1e9);
        return out;
    }
    /** End the live session and restore the player's options. The stored pose is kept for the next session. */
    public static JsonObject release()throws Exception {
        LabBridge.acquire("releasing the camera");
        try{return Minecraft.getInstance().submit(()->{endSession();return state();}).get(30,TimeUnit.SECONDS);}
        finally{LabBridge.release();}
    }

    @SubscribeEvent public static void fov(ViewportEvent.ComputeFov event){
        double fov=requestedFov;
        if(!Double.isNaN(fov)&&event.usedConfiguredFov())event.setFOV(fov);
    }
    @SubscribeEvent public static void tick(ClientTickEvent.Post event){
        if(!session)return;
        Minecraft mc=Minecraft.getInstance();
        if(mc.level==null)endSession();
        else if(pending==null&&System.nanoTime()-lastUsed>IDLE_NANOS&&!LabBridge.busy.get())endSession();
    }
}
