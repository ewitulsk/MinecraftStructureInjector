package dev.structurelab;

import com.google.gson.*;
import com.sun.net.httpserver.HttpServer;
import net.minecraft.client.Minecraft;
import net.minecraft.nbt.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicBoolean;

/** Local transport. No remote binding, arbitrary command execution, or world creation API. */
public final class LabBridge {
    public static final Gson GSON=new GsonBuilder().setPrettyPrinting().create();
    public static Path root;
    public static volatile Job job;
    /** One exclusive user of the world and camera at a time: jobs, live camera frames, patches, snapshots and walks. */
    static final AtomicBoolean busy=new AtomicBoolean();
    static void acquire(String what){if(!busy.compareAndSet(false,true))throw new IllegalStateException("A job or camera request is active; wait for it before "+what);}
    static void release(){busy.set(false);}
    /** A revision whose blocks are fully placed: captured ("complete") or placed without capture ("placed"). */
    static boolean ready(Job j){return j!=null&&(j.state.equals("complete")||j.state.equals("placed"));}
    static Job requireReady(){Job j=job;if(!ready(j))throw new IllegalStateException("Submit a structure and wait for it to reach 'placed' or 'complete' first");return j;}
    private static final ExecutorService IO=Executors.newSingleThreadExecutor(r->{Thread t=new Thread(r,"Structure Lab jobs");t.setDaemon(true);return t;});
    public static final class Job {
        public final String revision=UUID.randomUUID().toString();
        public volatile String state="validating",error="";
        public volatile int captured=0;
        public volatile int processed=0,workTotal=0;
        public Boolean pauseBefore;
        public String sha256;
        public final Path directory;
        public final net.minecraft.server.MinecraftServer world=LabSession.server;
        public JsonArray views=new JsonArray();
        public final List<JsonObject> captures=new CopyOnWriteArrayList<>();
        public volatile boolean cancelled;
        /** False when submitted with capture=false: the job ends in the "placed" state without screenshots. */
        public boolean capture=true;
        public Job() throws Exception { directory=root.resolve("revisions").resolve(revision);Files.createDirectories(directory); }
        public JsonObject json() {
            JsonObject j=new JsonObject();j.addProperty("revision",revision);j.addProperty("state",state);j.addProperty("error",error);
            j.addProperty("captured",captured);j.addProperty("total",views.size());j.addProperty("sha256",sha256);
            j.addProperty("processed",processed);j.addProperty("work_total",workTotal);
            j.addProperty("capture",capture);j.addProperty("dirty",this==LabBridge.job&&LabSession.dirty);j.addProperty("patches",this==LabBridge.job?LabSession.patchCount:0);
            j.add("views",views);j.add("captures",GSON.toJsonTree(captures));j.addProperty("directory",directory.toString());
            return j;
        }
    }
    public static void start() {
        try {
            root=Minecraft.getInstance().gameDirectory.toPath().toAbsolutePath().normalize().resolve("structurelab"); Files.createDirectories(root);
            String token=UUID.randomUUID().toString()+UUID.randomUUID();
            HttpServer http=HttpServer.create(new InetSocketAddress(InetAddress.getByName("127.0.0.1"),0),0);
            http.setExecutor(Executors.newFixedThreadPool(2,r->{Thread t=new Thread(r,"Structure Lab HTTP");t.setDaemon(true);return t;}));
            http.createContext("/rpc",exchange->{
                int status=200; JsonObject response;
                try {
                    if(!("Bearer "+token).equals(exchange.getRequestHeaders().getFirst("Authorization"))) throw new IllegalArgumentException("Unauthorized");
                    if(!exchange.getRequestMethod().equals("POST")) throw new IllegalArgumentException("POST required");
                    byte[] body=exchange.getRequestBody().readNBytes(1024*1024+1);
                    if(body.length>1024*1024) throw new IllegalArgumentException("Request too large");
                    response=rpc(JsonParser.parseString(new String(body,StandardCharsets.UTF_8)).getAsJsonObject());
                }catch(Exception e){status=400;response=new JsonObject();response.addProperty("error",message(e));}
                byte[] data=GSON.toJson(response).getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type","application/json");exchange.sendResponseHeaders(status,data.length);
                try(var out=exchange.getResponseBody()){out.write(data);}
            });
            http.start();
            JsonObject connection=new JsonObject();connection.addProperty("url","http://127.0.0.1:"+http.getAddress().getPort()+"/rpc");connection.addProperty("token",token);
            Files.writeString(root.resolve("connection.json"),GSON.toJson(connection));
        }catch(Exception e){throw new IllegalStateException("Cannot start Structure Lab bridge",e);}
    }
    static String message(Throwable e){while(e.getCause()!=null)e=e.getCause();return e.getClass().getSimpleName()+": "+e.getMessage();}
    static <T>T onServer(Callable<T> fn)throws Exception {
        var server=LabSession.server;if(server==null)throw new IllegalStateException("No single-player world is open");
        return server.submit(()->{try{return fn.call();}catch(Exception e){throw new CompletionException(e);}}).get(90,TimeUnit.SECONDS);
    }
    static <T>T onServer(Job j,Callable<T> fn)throws Exception {
        return onServer(()->{if(j.world!=LabSession.server)throw new IllegalStateException("Lab world changed during job");return fn.call();});
    }
    static JsonObject rpc(JsonObject request)throws Exception {
        String op=request.get("op").getAsString();
        switch(op){
            case "shutdown": {
                if(!Boolean.getBoolean("structurelab.hiddenClient"))throw new IllegalStateException("Shutdown is available only in an isolated hidden client");
                Minecraft.getInstance().execute(()->Minecraft.getInstance().stop());return new JsonObject();
            }
            case "status": {JsonObject result=LabSession.status();var screen=Minecraft.getInstance().screen;result.addProperty("screen",screen==null?null:screen.getClass().getName());result.addProperty("mods",net.neoforged.fml.ModList.get().size());if(job!=null)result.add("job",job.json());result.add("camera",LiveCamera.state());return result;}
            case "blocks": return onServer(()->LabSession.blocks(request.has("query")?request.get("query").getAsString():""));
            case "inspect": return onServer(()->LabSession.inspect(request.getAsJsonArray("positions"),request.has("absolute")&&request.get("absolute").getAsBoolean()));
            case "clearance": return onServer(()->LabSession.clearance(request.getAsJsonArray("positions")));
            case "reachability": {
                if(job!=null&&!ready(job))throw new IllegalStateException("Finish placement before analysing reachability");
                return onServer(()->LabReach.analyze(request));
            }
            case "walk_route": {
                if(job!=null&&!ready(job))throw new IllegalStateException("Finish placement before testing movement");
                acquire("testing movement");
                boolean jump=request.has("jump")&&request.get("jump").getAsBoolean();
                try{return onServer(()->LabSession.walkRoute(request.getAsJsonArray("positions"),jump));}finally{release();}
            }
            case "tick": return onServer(()->LabSim.tick(request));
            case "catalog": return onServer(()->LabCatalog.build(root.resolve("catalog")));
            case "block_shapes": return onServer(()->LabCatalog.shapes(request.getAsJsonArray("blocks")));
            case "fidelity": {
                if(job!=null&&!ready(job))throw new IllegalStateException("Finish placement before checking schematic fidelity");
                return onServer(LabCatalog::fidelity);
            }
            case "command": {
                if(job!=null&&!ready(job))throw new IllegalStateException("Finish placement before running commands");
                return onServer(()->LabSim.command(request.get("command").getAsString()));
            }
            case "player": return onServer(()->LabPlayer.setup(request));
            case "reach": return onServer(()->LabPlayer.reach(request));
            case "use": return LabPlayer.use(request);
            case "aim": return LabPlayer.aim(request);
            case "controller_state": return LabController.clientState();
            case "key": return LabPlayer.key(request);
            case "sublevels": return onServer(()->LabSable.list(request));
            case "command_usage": return onServer(()->LabSim.usage(request.get("root").getAsString()));
            case "entities": return onServer(()->LabSim.entities(request));
            case "controller": return onServer(() -> LabController.set(request));
            case "computer_status": return onServer(() -> LabComputers.inspect(request));
            case "create_test": return onServer(() -> LabCreate.test(request));
            case "block_entities": return onServer(()->LabSim.blockEntities(request.getAsJsonArray("positions"),request.has("absolute")&&request.get("absolute").getAsBoolean()));
            case "camera": return LiveCamera.shoot(request);
            case "camera_state": return LiveCamera.state();
            case "camera_pick": return LiveCamera.pick(request);
            case "camera_release": return LiveCamera.release();
            case "patch": {
                Job current=requireReady();
                acquire("patching blocks");
                try{JsonObject out=onServer(current,()->LabSession.patch(request.getAsJsonArray("ops")));LiveCamera.worldChanged=true;return out;}finally{release();}
            }
            case "snapshot": {
                Job current=requireReady();
                acquire("taking a snapshot");
                try{
                    CompoundTag tag=onServer(current,()->LabSession.snapshot(current.directory.resolve("structure.nbt")));
                    Path temp=current.directory.resolve("structure.tmp");NbtIo.writeCompressed(tag,temp);
                    onServer(current,()->LabSession.validate(temp));
                    Files.move(temp,current.directory.resolve("structure.nbt"),StandardCopyOption.REPLACE_EXISTING);
                    current.sha256=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(current.directory.resolve("structure.nbt"))));
                    onServer(current,()->{LabSession.patched.clear();LabSession.dirty=false;return true;});persist(current);
                    Path latest=root.resolve("latest.json");Files.writeString(latest,GSON.toJson(current.json()));
                    JsonObject out=current.json();out.addProperty("blocks",tag.getList("blocks",Tag.TAG_COMPOUND).size());out.addProperty("palette",tag.getList("palette",Tag.TAG_COMPOUND).size());return out;
                }finally{release();}
            }
            case "job": {if(job==null)throw new IllegalStateException("No job submitted");return job.json();}
            case "cancel": {if(job!=null)job.cancelled=true;return job==null?new JsonObject():job.json();}
            case "validate": {
                CompoundTag tag=onServer(()->LabSession.validate(Path.of(request.get("path").getAsString())));
                JsonObject out=new JsonObject();out.addProperty("valid",true);out.addProperty("blocks",tag.getList("blocks", Tag.TAG_COMPOUND).size());return out;
            }
            case "submit": {
                onServer(()->{LabSession.requireLab();return true;});
                acquire("submitting");
                Job next;
                try{next=new Job();next.capture=!request.has("capture")||request.get("capture").getAsBoolean();}catch(Exception e){busy.set(false);throw e;}
                job=next;
                IO.execute(()->runSubmission(next,request));return next.json();
            }
            case "recapture": {
                Job previous=job;
                if(!ready(previous))throw new IllegalStateException("Place a revision before recapturing");
                if(!previous.revision.equals(request.get("revision").getAsString()))throw new IllegalArgumentException("Stale revision");
                onServer(previous,()->{LabSession.requireLab();return true;});
                acquire("recapturing");
                try{
                    Job next=new Job();next.sha256=previous.sha256;
                    next.views=request.has("views")?expandViews(request.getAsJsonArray("views"),new CompoundTag()):previous.views.deepCopy();
                    Files.copy(previous.directory.resolve("structure.nbt"),next.directory.resolve("structure.nbt"));
                    next.state="capturing";job=next;persist(next);Minecraft.getInstance().execute(()->LabCapture.begin(next));return next.json();
                }catch(Exception e){busy.set(false);throw e;}
            }
            default:throw new IllegalArgumentException("Unknown operation: "+op);
        }
    }
    static void runSubmission(Job next,JsonObject request){
        try{
            Path source=Path.of(request.get("path").getAsString());
            if(Files.size(source)>64L*1024*1024)throw new IllegalArgumentException("Compressed NBT exceeds 64 MiB limit");
            Path input=next.directory.resolve("input.nbt");Files.copy(source,input);
            next.sha256=HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(input)));
            CompoundTag tag=onServer(next,()->LabSession.validate(input));
            JsonArray pads=LabSession.extractPads(tag);
            JsonArray defined=request.has("views")?request.getAsJsonArray("views").deepCopy():new JsonArray();
            for(JsonElement pad:pads)defined.add(pad);
            next.views=expandViews(defined,tag);
            Path clean=next.directory.resolve("structure.nbt");NbtIo.writeCompressed(tag,clean);
            onServer(next,()->LabSession.validate(clean)); // includes replacement block validation
            if(next.cancelled)throw new CancellationException();
            next.state="placing";persist(next);
            CompletableFuture<Void> clientReady=new CompletableFuture<>();
            Minecraft.getInstance().execute(()->{LiveCamera.endSession();next.pauseBefore=Minecraft.getInstance().options.pauseOnLostFocus;Minecraft.getInstance().options.pauseOnLostFocus=false;Minecraft.getInstance().setScreen(null);clientReady.complete(null);});
            clientReady.get(30,TimeUnit.SECONDS);
            onServer(next,()->LabPlacement.begin(tag,next)).get(300,TimeUnit.SECONDS);
            LiveCamera.worldChanged=true;
            if(next.cancelled)throw new CancellationException();
            if(!next.capture){
                Minecraft.getInstance().execute(()->{if(next.pauseBefore!=null)Minecraft.getInstance().options.pauseOnLostFocus=next.pauseBefore;});
                complete(next,"placed");return;
            }
            next.state="capturing";persist(next);
            Minecraft.getInstance().execute(()->LabCapture.begin(next));
        }catch(Exception e){fail(next,e);}
    }
    static JsonArray expandViews(JsonArray pads,CompoundTag tag){
        if(pads.isEmpty()){
            JsonObject v=new JsonObject();v.addProperty("id","spawn");v.addProperty("label","Generated exterior view");v.addProperty("spawn",true);
            v.add("position",GSON.toJsonTree(new double[]{-8,7,-8}));v.addProperty("yaw",-45);v.addProperty("pitch",25);pads.add(v);
        }
        List<JsonObject> views=new ArrayList<>();Set<String> ids=new HashSet<>();
        for(JsonElement entry:pads){
            JsonObject pad=entry.getAsJsonObject();String id=pad.get("id").getAsString();
            if(!id.matches("[a-zA-Z0-9_-]{1,64}")||!ids.add(id))throw new IllegalArgumentException("View IDs must be unique, simple file-safe names");
            JsonArray angles=pad.has("angles")?pad.getAsJsonArray("angles"):new JsonArray();
            if(angles.isEmpty()){JsonObject a=new JsonObject();a.addProperty("id","default");a.add("yaw",pad.get("yaw"));a.add("pitch",pad.get("pitch"));angles.add(a);}
            Set<String> angleIds=new HashSet<>();
            for(JsonElement a:angles){
                JsonObject angle=a.getAsJsonObject(),v=pad.deepCopy();v.remove("angles");String aid=angle.get("id").getAsString();
                if(!aid.matches("[a-zA-Z0-9_-]{1,64}")||!angleIds.add(aid))throw new IllegalArgumentException("Angle IDs must be unique within a pad");
                v.addProperty("angle",aid);v.add("yaw",angle.get("yaw"));v.add("pitch",angle.get("pitch"));
                if(angle.has("fov"))v.add("fov",angle.get("fov"));
                if(!v.has("fov"))v.addProperty("fov",70);
                if(!v.has("eye_height"))v.addProperty("eye_height",1.62);
                if(v.has("render_distance")){
                    double distance=v.get("render_distance").getAsDouble();
                    if(!Double.isFinite(distance)||distance!=Math.rint(distance)||distance<4||distance>24)throw new IllegalArgumentException("Render distance must be an integer between 4 and 24 chunks");
                }
                double eye=v.get("eye_height").getAsDouble();
                if(!Double.isFinite(eye)||eye<0||eye>4)throw new IllegalArgumentException("Eye height must be between 0 and 4");
                JsonArray p=v.getAsJsonArray("position");if(p==null||p.size()!=3)throw new IllegalArgumentException("View needs a 3D position");
                for(JsonElement n:p)if(!Double.isFinite(n.getAsDouble())||Math.abs(n.getAsDouble())>2048)throw new IllegalArgumentException("Invalid view coordinates");
                float yaw=v.get("yaw").getAsFloat(),pitch=v.get("pitch").getAsFloat();int fov=v.get("fov").getAsInt();
                if(!Float.isFinite(yaw)||!Float.isFinite(pitch)||pitch < -90||pitch>90||fov<30||fov>110)throw new IllegalArgumentException("Invalid camera angles or FOV");
                views.add(v);
            }
        }
        if(views.size()>1024)throw new IllegalArgumentException("At most 1024 captured angles are supported");
        views.sort(Comparator.comparing(v->!(v.has("spawn")&&v.get("spawn").getAsBoolean())));
        JsonArray out=new JsonArray();views.forEach(out::add);return out;
    }
    public static void persist(Job j)throws Exception {
        Path temp=j.directory.resolve("manifest.tmp");Files.writeString(temp,GSON.toJson(j.json()));
        Files.move(temp,j.directory.resolve("manifest.json"),StandardCopyOption.REPLACE_EXISTING);
    }
    public static void fail(Job j,Throwable e){
        j.state=j.cancelled?"cancelled":"failed";j.error=message(e);
        j.cancelled=true; // Stop queued chunk work after an I/O or placement timeout.
        try{persist(j);}catch(Exception ignored){}busy.set(false);
        if(j.pauseBefore!=null)Minecraft.getInstance().execute(()->Minecraft.getInstance().options.pauseOnLostFocus=j.pauseBefore);
    }
    public static void complete(Job j){complete(j,"complete");}
    public static void complete(Job j,String finalState){
        IO.execute(()->{
            try{
                j.state=finalState;persist(j);
                Path latest=root.resolve("latest.json");String old=null;
                if(Files.exists(latest))old=JsonParser.parseString(Files.readString(latest)).getAsJsonObject().get("revision").getAsString();
                Files.writeString(latest,GSON.toJson(j.json()));
                if(old!=null&&!old.equals(j.revision)){
                    Path oldDir=root.resolve("revisions").resolve(old).normalize();
                    if(old.matches("[a-f0-9-]{36}")&&oldDir.getParent().equals(root.resolve("revisions"))&&Files.isDirectory(oldDir)){
                        try(var paths=Files.walk(oldDir)){for(Path p:paths.sorted(Comparator.reverseOrder()).toList())Files.delete(p);}
                    }
                }
                busy.set(false);
            }catch(Exception e){fail(j,e);}
        });
    }
}
