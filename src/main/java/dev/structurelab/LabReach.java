package dev.structurelab;

import com.google.gson.*;
import it.unimi.dsi.fastutil.longs.Long2IntOpenHashMap;
import net.minecraft.core.BlockPos;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.tags.BlockTags;
import net.minecraft.world.phys.AABB;
import java.util.*;

/**
 * Where can a player get to? A flood fill over standing positions using the live world's collision shapes.
 * Moves: walk (0.6 step-up), optional jump (1.25 rise), fall to the next support, and climb ladders/vines/scaffolding.
 * Nodes outside the declared bounds are escapes: they are reported with the path that leads to them and are not
 * expanded, so the fill never runs off across the superflat world. Server thread only.
 */
public final class LabReach {
    static final double STEP=0.6,JUMP=1.25,BODY=1.8,HALF=0.3;
    static final int MAX_NODES=1_000_000;
    private static final int[][] DIRS={{1,0},{-1,0},{0,1},{0,-1}};

    private record Node(int x,int z,double s){long key(){return (((long)(x+4096))<<40)|(((long)(z+4096))<<20)|(long)Math.round((s+1024)*16);}}

    private final ServerLevel level;
    private final int ox,oy,oz;
    private final boolean jump;
    private final double maxDrop;
    private final int[] min,max;
    private final List<Node> nodes=new ArrayList<>();
    private final IntArrayList parents=new IntArrayList();
    private final Long2IntOpenHashMap seen=new Long2IntOpenHashMap();

    private LabReach(ServerLevel level,boolean jump,double maxDrop,int[] min,int[] max){
        this.level=level;ox=LabSession.ORIGIN.getX();oy=LabSession.ORIGIN.getY();oz=LabSession.ORIGIN.getZ();
        this.jump=jump;this.maxDrop=maxDrop;this.min=min;this.max=max;seen.defaultReturnValue(-1);
    }
    /** Tiny growable int list; avoids boxing a million parents. */
    private static final class IntArrayList{int[] a=new int[1024];int n;void add(int v){if(n==a.length)a=Arrays.copyOf(a,n*2);a[n++]=v;}int get(int i){return a[i];}}

    private AABB body(int x,double s,int z,double top){double cx=ox+x+0.5,cz=oz+z+0.5;return new AABB(cx-HALF,oy+s+0.001,cz-HALF,cx+HALF,oy+top,cz+HALF);}
    private boolean fits(int x,double s,int z){return level.noCollision(body(x,s,z,s+BODY));}
    /** Clear column from s up to top+BODY: used for falls and for rising before a step. */
    private boolean clear(int x,double from,double to,int z){return level.noCollision(body(x,from,z,to+BODY));}
    private boolean supported(int x,double s,int z){
        double cx=ox+x+0.5,cz=oz+z+0.5;
        return !level.noCollision(new AABB(cx-0.29,oy+s-0.08,cz-0.29,cx+0.29,oy+s,cz+0.29));
    }
    private boolean climbable(int x,double s,int z){
        BlockPos p=new BlockPos(ox+x,oy+(int)Math.floor(s+0.001),oz+z);
        var state=level.getBlockState(p);
        return state.is(BlockTags.CLIMBABLE);
    }
    /** Standing surface heights (tops of collision boxes) in a column, highest first, within [lo, hi]. */
    private List<Double> surfaces(int x,int z,double lo,double hi){
        TreeSet<Double> out=new TreeSet<>(Comparator.reverseOrder());
        BlockPos.MutableBlockPos p=new BlockPos.MutableBlockPos();
        for(int y=(int)Math.floor(hi);y>=(int)Math.floor(lo)-1;y--){
            p.set(ox+x,oy+y,oz+z);
            var shape=level.getBlockState(p).getCollisionShape(level,p);
            if(shape.isEmpty())continue;
            for(AABB box:shape.toAabbs()){double t=y+box.maxY;if(t>=lo-1e-6&&t<=hi+1e-6)out.add(Math.round(t*16)/16.0);}
        }
        return new ArrayList<>(out);
    }
    /** The surface a player lands on after walking off at height s into column (x,z): the highest support at or below s. */
    private Double landing(int x,int z,double s){
        for(double t:surfaces(x,z,Math.max(s-maxDrop,-64),s)){
            if(clear(x,t,s,z)&&supported(x,t,z))return t;
            if(!clear(x,t,s,z))return null; // something between the step-off height and this surface
        }
        return null;
    }
    private boolean inside(Node n){return n.x>=min[0]&&n.x<max[0]&&n.z>=min[2]&&n.z<max[2]&&n.s>=min[1]&&n.s<max[1];}
    private int add(Node n,int parent,ArrayDeque<Integer> queue,List<Integer> escapes){
        long k=n.key();if(seen.containsKey(k))return -1;
        int id=nodes.size();nodes.add(n);parents.add(parent);seen.put(k,id);
        if(inside(n))queue.add(id);else escapes.add(id);
        return id;
    }
    private void expand(int id,ArrayDeque<Integer> queue,List<Integer> escapes){
        Node n=nodes.get(id);boolean onLadder=climbable(n.x,n.s,n.z);
        double rise=onLadder?Math.floor(n.s+0.001)+1+STEP-n.s:(jump?JUMP:STEP);
        for(int[] d:DIRS){
            int x=n.x+d[0],z=n.z+d[1];
            Node next=null;
            for(double t:surfaces(x,z,n.s+1e-6,n.s+rise)){ // step or jump up
                if(clear(n.x,n.s,t,n.z)&&fits(x,t,z)&&supported(x,t,z)){next=new Node(x,z,t);break;}
            }
            if(next==null&&fits(x,n.s,z)){
                if(climbable(x,n.s,z))next=new Node(x,z,n.s); // step sideways onto a ladder, no support needed
                else{Double t=landing(x,z,n.s);if(t!=null)next=new Node(x,z,t);}
            }
            if(next!=null)add(next,id,queue,escapes);
        }
        if(onLadder){
            double up=Math.floor(n.s+0.001)+1;
            if(climbable(n.x,up,n.z)&&clear(n.x,n.s,up,n.z))add(new Node(n.x,n.z,up),id,queue,escapes);
            double down=Math.floor(n.s+0.001)-1;
            if(climbable(n.x,down,n.z)&&clear(n.x,down,n.s,n.z))add(new Node(n.x,n.z,down),id,queue,escapes);
            else{Double t=landing(n.x,n.z,n.s-0.01);if(t!=null&&t<n.s)add(new Node(n.x,n.z,t),id,queue,escapes);}
        }
    }
    private JsonArray path(int id){
        ArrayDeque<double[]> out=new ArrayDeque<>();
        for(int i=id;i>=0;i=parents.get(i)){Node n=nodes.get(i);out.addFirst(new double[]{n.x,n.s,n.z});}
        JsonArray a=new JsonArray();out.forEach(p->a.add(LabBridge.GSON.toJsonTree(p)));return a;
    }
    private static int[] ints(JsonArray a){int[] v=new int[3];for(int i=0;i<3;i++)v[i]=(int)Math.floor(a.get(i).getAsDouble());return v;}

    public static JsonObject analyze(JsonObject request){
        LabSession.requireLab();
        if(LabSession.previousSize==null)throw new IllegalStateException("Place a structure first");
        int[] size=LabSession.previousSize;
        int[] min={0,0,0},max=size.clone();
        if(request.has("bounds")){JsonObject b=request.getAsJsonObject("bounds");min=ints(b.getAsJsonArray("min"));max=ints(b.getAsJsonArray("max"));for(int i=0;i<3;i++)max[i]++;}
        boolean jump=!request.has("jump")||request.get("jump").getAsBoolean();
        double maxDrop=request.has("max_drop")?request.get("max_drop").getAsDouble():1024;
        LabReach r=new LabReach(LabSession.server.overworld(),jump,maxDrop,min,max);
        ArrayDeque<Integer> queue=new ArrayDeque<>();List<Integer> escapes=new ArrayList<>();
        JsonArray starts=request.getAsJsonArray("starts");
        if(starts==null||starts.isEmpty())throw new IllegalArgumentException("Provide at least one start [x,y,z] (feet)");
        JsonArray badStarts=new JsonArray();
        for(JsonElement e:starts){
            JsonArray p=e.getAsJsonArray();int x=(int)Math.floor(p.get(0).getAsDouble()),z=(int)Math.floor(p.get(2).getAsDouble());double y=p.get(1).getAsDouble();
            Double t=r.landing(x,z,y+0.5);
            if(t==null||!r.fits(x,t,z)){badStarts.add(p);continue;}
            r.add(new Node(x,z,t),-1,queue,escapes);
        }
        while(!queue.isEmpty()){
            if(r.nodes.size()>MAX_NODES)throw new IllegalStateException("Reachability exceeded "+MAX_NODES+" positions; tighten the bounds");
            r.expand(queue.poll(),queue,escapes);
        }
        JsonObject out=new JsonObject();
        out.addProperty("method","native_collision_flood_fill");out.addProperty("jump",jump);
        out.addProperty("reachable",r.nodes.size()-escapes.size());out.addProperty("escapes",escapes.size());
        out.add("bounds",LabBridge.GSON.toJsonTree(new int[][]{min,{max[0]-1,max[1]-1,max[2]-1}}));
        out.add("bad_starts",badStarts);
        // Escapes: one sample per 4x4 area, each with the path from a start so the leak can be located.
        JsonArray samples=new JsonArray();Set<Long> areas=new HashSet<>();
        for(int id:escapes){
            Node n=r.nodes.get(id);if(!areas.add(((long)(n.x>>2)<<32)|((n.z>>2)&0xffffffffL))||samples.size()>=20)continue;
            JsonObject s=new JsonObject();s.add("pos",LabBridge.GSON.toJsonTree(new double[]{n.x,n.s,n.z}));
            JsonArray path=r.path(id);s.add("from",path.size()>1?path.get(path.size()-2):JsonNull.INSTANCE);
            s.add("path",path);samples.add(s);
        }
        out.add("escape_samples",samples);
        JsonObject targets=new JsonObject();
        if(request.has("targets"))for(var entry:request.getAsJsonObject("targets").entrySet()){
            JsonArray p=entry.getValue().getAsJsonArray();int x=(int)Math.floor(p.get(0).getAsDouble()),z=(int)Math.floor(p.get(2).getAsDouble());double y=p.get(1).getAsDouble();
            int hit=-1;
            for(int i=0;i<r.nodes.size();i++){Node n=r.nodes.get(i);if(n.x==x&&n.z==z&&Math.abs(n.s-y)<0.65){hit=i;break;}}
            JsonObject t=new JsonObject();t.addProperty("reached",hit>=0);
            if(hit>=0)t.add("path",r.path(hit));
            targets.add(entry.getKey(),t);
        }
        out.add("targets",targets);
        if(request.has("include_cells")&&request.get("include_cells").getAsBoolean()){
            JsonArray cells=new JsonArray();
            for(Node n:r.nodes){JsonArray c=new JsonArray();c.add(n.x);c.add(n.s);c.add(n.z);cells.add(c);}
            out.add("cells",cells);
        }
        return out;
    }
}
