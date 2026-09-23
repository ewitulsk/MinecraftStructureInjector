package dev.structurelab;

import com.google.gson.*;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.nbt.*;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.storage.LevelResource;
import java.nio.file.*;
import java.util.*;

/** Server-thread-only world operations. The lab dimension type is the persistent opt-in. */
public final class LabSession {
    public static volatile MinecraftServer server;
    private static final ResourceLocation LAB = ResourceLocation.fromNamespaceAndPath("structurelab", "lab");
    public static final BlockPos ORIGIN = new BlockPos(0, -60, 0);
    public static final long MAX_VOLUME = 16_000_000L;
    public static final int MAX_BLOCKS = 1_000_000;
    public static final int MAX_ENTITIES = 4096;
    static int[] previousSize;
    static Path ledger;
    /** Live edits applied with patch() since the last full placement; snapshot() folds them into structure.nbt. */
    static final it.unimi.dsi.fastutil.longs.LongOpenHashSet patched = new it.unimi.dsi.fastutil.longs.LongOpenHashSet();
    public static volatile boolean dirty;
    public static volatile int patchCount;
    public static final int MAX_PATCH_POSITIONS = 262_144;
    private static final int PATCH_FLAGS = Block.UPDATE_CLIENTS | Block.UPDATE_KNOWN_SHAPE | Block.UPDATE_SUPPRESS_DROPS;
    static void resetPatches() { patched.clear(); dirty = false; patchCount = 0; }
    public static void open(MinecraftServer value) {
        server = value;
        previousSize = null;
        resetPatches();
        ledger = value.getWorldPath(LevelResource.ROOT).resolve("structurelab-placement.json");
        if (!isLab()) return;
        if (Boolean.getBoolean("structurelab.hiddenClient") && value.getWorldData() instanceof net.minecraft.world.level.storage.PrimaryLevelData data)
            data.withConfirmedWarning(true);
        try {
            if (Files.exists(ledger)) previousSize = JsonParser.parseString(Files.readString(ledger)).getAsJsonArray().asList().stream().mapToInt(JsonElement::getAsInt).toArray();
        } catch (Exception e) { throw new IllegalStateException("Cannot read lab recovery ledger", e); }
        var rules = value.getGameRules();
        rules.getRule(GameRules.RULE_DAYLIGHT).set(false, value);
        rules.getRule(GameRules.RULE_WEATHER_CYCLE).set(false, value);
        rules.getRule(GameRules.RULE_DOMOBSPAWNING).set(false, value);
        rules.getRule(GameRules.RULE_RANDOMTICKING).set(0, value);
        // Command blocks remain disabled in the lab server configuration.
        value.getCommands().performPrefixedCommand(value.createCommandSourceStack(), "time set noon");
        value.getCommands().performPrefixedCommand(value.createCommandSourceStack(), "weather clear");
        value.tickRateManager().setFrozen(true);
    }
    public static void close(MinecraftServer value) { LabPlacement.closed(value); if (server == value) { server = null; previousSize = null; resetPatches(); } }
    public static boolean isLab() {
        return server != null && server.overworld().dimensionTypeRegistration().unwrapKey().map(k -> k.location().equals(LAB)).orElse(false);
    }
    public static void requireLab() {
        if (!isLab()) throw new IllegalStateException("Open a single-player world created with the Structure Lab preset");
    }
    public static JsonObject status() {
        JsonObject out = new JsonObject();
        out.addProperty("connected", server != null); out.addProperty("lab_world", isLab());
        out.addProperty("minecraft", "1.21.1"); out.addProperty("max_width", 1024); out.addProperty("max_length", 1024);
        out.addProperty("max_angles", 1024); out.addProperty("max_volume", MAX_VOLUME);
        out.addProperty("max_clear_volume", MAX_VOLUME * 2);
        out.addProperty("max_blocks", MAX_BLOCKS); out.addProperty("placement", "chunk_batched");
        out.addProperty("max_height", server == null ? 380 : Math.min(1024, server.overworld().getMaxBuildHeight() - 1 - ORIGIN.getY() + 1));
        out.add("origin", LabBridge.GSON.toJsonTree(new int[]{0, -60, 0}));
        return out;
    }
    public static JsonObject blocks(String query) {
        JsonObject out = new JsonObject();
        BuiltInRegistries.BLOCK.entrySet().stream().filter(e -> e.getKey().location().toString().contains(query)).limit(200).forEach(e -> {
            JsonObject props = new JsonObject();
            e.getValue().getStateDefinition().getProperties().forEach(p -> props.add(p.getName(), LabBridge.GSON.toJsonTree(p.getPossibleValues().stream().map(Object::toString).toList())));
            out.add(e.getKey().location().toString(), props);
        });
        return out;
    }
    public static CompoundTag validate(Path input) throws Exception {
        CompoundTag tag = NbtIo.readCompressed(input, NbtAccounter.create(256L * 1024 * 1024));
        if (!tag.contains("size", Tag.TAG_LIST) || !tag.contains("palette", Tag.TAG_LIST) || !tag.contains("blocks", Tag.TAG_LIST)) throw new IllegalArgumentException("Missing required structure lists");
        ListTag size = tag.getList("size", Tag.TAG_INT);
        if (size.size()!=3) throw new IllegalArgumentException("size must contain three integers");
        int x=size.getInt(0), y=size.getInt(1), z=size.getInt(2);
        if (x<1 || y<1 || z<1 || x>1024 || z>1024 || y>1024 || (long)x*y*z>MAX_VOLUME) throw new IllegalArgumentException("Structure exceeds reported dimension or volume limits");
        if (server != null && ORIGIN.getY()+y-1>server.overworld().getMaxBuildHeight() - 1) throw new IllegalArgumentException("Structure exceeds world height");
        if (tag.contains("palettes")) throw new IllegalArgumentException("Multiple palettes are not supported in milestone 1");
        ListTag palette=tag.getList("palette", Tag.TAG_COMPOUND);
        if (palette.isEmpty()) throw new IllegalArgumentException("Empty palette");
        for (Tag entry:palette) {
            if (!(entry instanceof CompoundTag state)) throw new IllegalArgumentException("Invalid palette entry");
            String name=state.getString("Name");
            ResourceLocation id=ResourceLocation.parse(name);
            if (!BuiltInRegistries.BLOCK.containsKey(id)) throw new IllegalArgumentException("Unknown block: "+name);
            Block block=BuiltInRegistries.BLOCK.get(id);
            CompoundTag properties=state.getCompound("Properties");
            for (String key:properties.getAllKeys()) {
                var property=block.getStateDefinition().getProperty(key);
                if (property==null || property.getValue(properties.getString(key)).isEmpty()) throw new IllegalArgumentException("Invalid property: "+name+"."+key);
            }
        }
        Set<Long> positions=new HashSet<>();
        if(tag.getList("blocks", Tag.TAG_COMPOUND).size()>MAX_BLOCKS)throw new IllegalArgumentException("At most "+MAX_BLOCKS+" explicit block records");
        for (Tag entry:tag.getList("blocks", Tag.TAG_COMPOUND)) {
            CompoundTag b=(CompoundTag)entry;
            if (!b.contains("state", Tag.TAG_INT)) throw new IllegalArgumentException("Missing palette index");
            int state=b.getInt("state");
            if (state<0 || state>=palette.size()) throw new IllegalArgumentException("Invalid palette index");
            ListTag p=b.getList("pos", Tag.TAG_INT);
            if (p.size()!=3) throw new IllegalArgumentException("Invalid block position");
            int px=p.getInt(0),py=p.getInt(1),pz=p.getInt(2);
            if (px<0 || py<0 || pz<0 || px>=x || py>=y || pz>=z) throw new IllegalArgumentException("Block outside bounds");
            if (!positions.add(BlockPos.asLong(px,py,pz))) throw new IllegalArgumentException("Duplicate block position");
        }
        ListTag entities=tag.getList("entities", Tag.TAG_COMPOUND);
        if (entities.size()>MAX_ENTITIES) throw new IllegalArgumentException("At most "+MAX_ENTITIES+" entities");
        for (Tag entry:entities) {
            CompoundTag e=(CompoundTag)entry;
            ListTag p=e.getList("pos", Tag.TAG_DOUBLE), bp=e.getList("blockPos", Tag.TAG_INT);
            if (p.size()!=3 || bp.size()!=3) throw new IllegalArgumentException("Entity needs pos (3 doubles) and blockPos (3 ints)");
            for (int i=0;i<3;i++) if (!Double.isFinite(p.getDouble(i)) || p.getDouble(i)<-1 || p.getDouble(i)>(i==0?x:i==1?y:z)+1) throw new IllegalArgumentException("Entity outside bounds");
            String id=e.getCompound("nbt").getString("id");
            ResourceLocation type=ResourceLocation.tryParse(id);
            if (type==null || !BuiltInRegistries.ENTITY_TYPE.containsKey(type)) throw new IllegalArgumentException("Unknown entity type: "+id);
            if (type.getPath().equals("player")) throw new IllegalArgumentException("Players cannot be templated");
        }
        return tag;
    }
    public static JsonArray extractPads(CompoundTag tag) {
        ListTag palette=tag.getList("palette", Tag.TAG_COMPOUND);
        Set<Integer> pads=new HashSet<>();
        for(int i=0;i<palette.size();i++) if(palette.getCompound(i).getString("Name").equals("structurelab:view_pad")) pads.add(i);
        JsonArray result=new JsonArray();
        CompoundTag air=new CompoundTag(); air.putString("Name","minecraft:air");
        for(Tag entry:tag.getList("blocks", Tag.TAG_COMPOUND)) {
            CompoundTag b=(CompoundTag)entry;
            if(!pads.contains(b.getInt("state"))) continue;
            CompoundTag view=b.getCompound("nbt").getCompound("view");
            String metadata=view.getString("json");
            if(metadata.isBlank()) throw new IllegalArgumentException("View pad needs nbt.view.json metadata");
            JsonObject v=JsonParser.parseString(metadata).getAsJsonObject();
            if(!v.has("position")) {
                ListTag p=b.getList("pos", Tag.TAG_INT);
                v.add("position",LabBridge.GSON.toJsonTree(new double[]{p.getInt(0)+0.5,p.getInt(1),p.getInt(2)+0.5}));
            }
            result.add(v);
            CompoundTag replacement=(view.contains("replacement", Tag.TAG_COMPOUND) ? view.getCompound("replacement") : air);
            palette.add(replacement.copy()); b.putInt("state",palette.size()-1); b.remove("nbt");
        }
        // Compact the palette so no mod identifiers survive export, even as unused entries.
        ListTag compact=new ListTag(); Map<Integer,Integer> remap=new HashMap<>();
        for(Tag entry:tag.getList("blocks", Tag.TAG_COMPOUND)) {
            CompoundTag b=(CompoundTag)entry; int old=b.getInt("state");
            int mapped=remap.computeIfAbsent(old,k->{compact.add(palette.get(k).copy());return compact.size()-1;});
            b.putInt("state",mapped);
        }
        tag.put("palette",compact);
        return result;
    }
    public static void move(JsonObject view) {
        requireLab();
        JsonArray p=view.getAsJsonArray("position");
        var player=server.getPlayerList().getPlayers().stream().findFirst().orElseThrow(()->new IllegalStateException("Player not connected"));
        player.setGameMode(GameType.SPECTATOR);
        double eye=view.has("eye_height")?view.get("eye_height").getAsDouble():1.62;
        player.teleportTo(server.overworld(),ORIGIN.getX()+p.get(0).getAsDouble(),ORIGIN.getY()+p.get(1).getAsDouble()+eye-player.getEyeHeight(),ORIGIN.getZ()+p.get(2).getAsDouble(),Set.of(),view.get("yaw").getAsFloat(),view.get("pitch").getAsFloat());
    }
    public static JsonObject inspect(JsonArray positions, boolean absolute) {
        requireLab(); JsonObject out=new JsonObject();
        if(positions.size()>4096)throw new IllegalArgumentException("At most 4096 positions");
        for(JsonElement e:positions) {JsonArray p=e.getAsJsonArray(); BlockPos b=new BlockPos(p.get(0).getAsInt(),p.get(1).getAsInt(),p.get(2).getAsInt()); if(!absolute)b=ORIGIN.offset(b); out.addProperty(p.toString(),server.overworld().getBlockState(b).toString());}
        return out;
    }
    /** Static native collision checks; this does not claim to simulate player movement. */
    public static JsonObject walkRoute(JsonArray positions, boolean allowJump) {
        requireLab();
        if(!Boolean.getBoolean("structurelab.hiddenClient"))throw new IllegalStateException("Movement tests require an isolated hidden client");
        if(positions.size()<2||positions.size()>512)throw new IllegalArgumentException("Route needs 2 to 512 points");
        var points=new ArrayList<net.minecraft.world.phys.Vec3>();
        for(var element:positions){
            var p=element.getAsJsonArray();if(p.size()!=3)throw new IllegalArgumentException("Expected XYZ");
            double x=p.get(0).getAsDouble(),y=p.get(1).getAsDouble(),z=p.get(2).getAsDouble();
            if(!Double.isFinite(x)||!Double.isFinite(y)||!Double.isFinite(z)||x<0||x>1024||y<0||y>380||z<0||z>1024)throw new IllegalArgumentException("Route outside lab limits");
            var point=new net.minecraft.world.phys.Vec3(x,y+ORIGIN.getY(),z);
            if(!points.isEmpty()&&point.distanceTo(points.get(points.size()-1))>4)throw new IllegalArgumentException("Route points must be at most four metres apart");
            points.add(point);
        }
        var player=server.getPlayerList().getPlayers().stream().findFirst().orElseThrow();
        var saved=player.position();var velocity=player.getDeltaMovement();var mode=player.gameMode.getGameModeForPlayer();
        float yaw=player.getYRot(),pitch=player.getXRot(),fall=player.fallDistance;
        boolean physics=player.noPhysics,flying=player.getAbilities().flying,invulnerable=player.getAbilities().invulnerable;
        JsonObject result=new JsonObject();JsonArray trace=new JsonArray();int reached=0,jumps=0,climbTicks=0;
        try {
            player.setGameMode(GameType.ADVENTURE);player.noPhysics=false;player.getAbilities().flying=false;player.getAbilities().invulnerable=true;
            var start=points.getFirst();player.setPos(start.x,start.y,start.z);player.setOnGround(true);
            for(int i=0;i<points.size();i++){
                var target=points.get(i);int steps=0;double vy=0;boolean airborne=false;
                while(steps++<80){
                    double dx=target.x-player.getX(),dz=target.z-player.getZ(),length=Math.hypot(dx,dz);
                    if(length<0.04&&Math.abs(target.y-player.getY())<0.65&&!airborne){reached++;break;}
                    boolean climbing=player.onClimbable();
                    double scale=length>0?Math.min(climbing?0.1:0.12,length)/length:0,dy;
                    if(climbing){
                        // Vanilla ladder physics: holding jump on a climbable rises 0.2/tick; descent is capped at 0.15/tick.
                        airborne=false;dy=target.y>player.getY()+0.05?0.2:-0.08;if(dy>0)climbTicks++;
                    }else if(airborne){vy=(vy-0.08)*0.98;dy=vy;}
                    else if(allowJump&&player.horizontalCollision&&player.onGround()&&target.y>player.getY()+0.3){
                        vy=0.42;dy=vy;airborne=true;jumps++; // vanilla jump impulse; gravity and drag as in LivingEntity.travel
                    }else dy=-0.08;
                    player.move(net.minecraft.world.entity.MoverType.SELF,new net.minecraft.world.phys.Vec3(dx*scale,dy,dz*scale));
                    if(airborne&&(player.onGround()||player.verticalCollisionBelow))airborne=false;
                }
                JsonObject sample=new JsonObject();sample.addProperty("point",i);sample.addProperty("reached",reached==i+1);
                sample.add("actual",LabBridge.GSON.toJsonTree(new double[]{player.getX(),player.getY()-ORIGIN.getY(),player.getZ()}));trace.add(sample);
                if(reached!=i+1)break;
            }
        } finally {
            player.setGameMode(mode);player.noPhysics=physics;player.getAbilities().flying=flying;player.getAbilities().invulnerable=invulnerable;
            player.teleportTo(saved.x,saved.y,saved.z);player.setYRot(yaw);player.setXRot(pitch);player.setDeltaMovement(velocity);player.fallDistance=fall;
        }
        result.addProperty("method",allowJump?"native_server_player_move_with_jumps":"native_server_player_move_no_jump");result.addProperty("passed",reached==points.size());
        result.addProperty("jumps",jumps);result.addProperty("climb_ticks",climbTicks);
        result.addProperty("reached",reached);result.addProperty("total",points.size());result.add("trace",trace);return result;
    }
    public static JsonObject clearance(JsonArray positions) {
        requireLab();
        if (positions.size()>10000) throw new IllegalArgumentException("At most 10000 clearance samples");
        JsonArray samples=new JsonArray(); int blocked=0,unsupported=0;
        var level=server.overworld();
        for (JsonElement element:positions) {
            JsonArray p=element.getAsJsonArray();
            if(p.size()!=3)throw new IllegalArgumentException("A sample needs three coordinates");
            double x=p.get(0).getAsDouble()+ORIGIN.getX(),y=p.get(1).getAsDouble()+ORIGIN.getY(),z=p.get(2).getAsDouble()+ORIGIN.getZ();
            if(!Double.isFinite(x)||!Double.isFinite(y)||!Double.isFinite(z))throw new IllegalArgumentException("Coordinates must be finite");
            var body=new net.minecraft.world.phys.AABB(x-0.3,y+0.001,z-0.3,x+0.3,y+1.8,z+0.3);
            boolean clear=level.noCollision(body);
            boolean supported=!level.noCollision(new net.minecraft.world.phys.AABB(x-0.29,y-0.08,z-0.29,x+0.29,y,z+0.29));
            JsonObject sample=new JsonObject();sample.add("position",p.deepCopy());sample.addProperty("clear",clear);sample.addProperty("supported",supported);
            samples.add(sample);if(!clear)blocked++;if(!supported)unsupported++;
        }
        JsonObject result=new JsonObject();result.addProperty("method","native_static_player_aabb");result.addProperty("blocked",blocked);result.addProperty("unsupported",unsupported);result.add("samples",samples);return result;
    }

    static BlockState parseState(String name, JsonObject properties) {
        if (!name.contains(":")) name = "minecraft:" + name;
        ResourceLocation id = ResourceLocation.tryParse(name);
        if (id == null || !BuiltInRegistries.BLOCK.containsKey(id)) throw new IllegalArgumentException("Unknown block: " + name);
        Block block = BuiltInRegistries.BLOCK.get(id);
        if (block == StructureLab.PAD.get()) throw new IllegalArgumentException("View pads cannot be patched in; use camera_save_view");
        BlockState state = block.defaultBlockState();
        if (properties != null) for (var entry : properties.entrySet()) state = withProperty(state, name, entry.getKey(), entry.getValue().getAsString());
        return state;
    }
    private static <T extends Comparable<T>> BlockState withProperty(BlockState state, String name, String key, String value) {
        @SuppressWarnings("unchecked") Property<T> property = (Property<T>) state.getBlock().getStateDefinition().getProperty(key);
        if (property == null) throw new IllegalArgumentException("Invalid property: " + name + "." + key);
        T parsed = property.getValue(value.toLowerCase(Locale.ROOT)).orElseThrow(() -> new IllegalArgumentException("Invalid value: " + name + "." + key + "=" + value));
        return state.setValue(property, parsed);
    }
    private static int[] relative(JsonObject op, String key, int[] size) {
        JsonArray p = op.getAsJsonArray(key);
        if (p == null || p.size() != 3) throw new IllegalArgumentException("'" + key + "' must be [x,y,z]");
        int[] out = new int[3];
        for (int i = 0; i < 3; i++) {
            double v = p.get(i).getAsDouble();
            if (v != Math.rint(v)) throw new IllegalArgumentException("Patch coordinates must be integers");
            out[i] = (int) v;
            if (out[i] < 0 || out[i] >= size[i]) throw new IllegalArgumentException("Patch position " + p + " is outside the placed structure bounds " + Arrays.toString(size));
        }
        return out;
    }
    /**
     * Apply set/fill/clear operations directly to the live lab world, without clearing or re-placing the build.
     * All operations are validated before any block changes. Positions are relative to the structure origin and
     * must stay inside the currently placed bounding box so the next submission's cleanup covers them.
     */
    public static JsonObject patch(JsonArray ops) {
        requireLab();
        if (previousSize == null) throw new IllegalStateException("No placed structure to patch");
        if (ops == null || ops.isEmpty()) throw new IllegalArgumentException("Provide at least one operation");
        int[] size = previousSize.clone();
        record Change(int[] min, int[] max, BlockState state) {}
        List<Change> changes = new ArrayList<>(); long total = 0;
        for (JsonElement element : ops) {
            JsonObject op = element.getAsJsonObject();
            String kind = op.has("op") ? op.get("op").getAsString() : "";
            JsonObject properties = op.has("properties") ? op.getAsJsonObject("properties") : null;
            int[] min, max; BlockState state;
            switch (kind) {
                case "set" -> { min = relative(op, "pos", size); max = min; state = parseState(op.get("block").getAsString(), properties); }
                case "fill", "clear" -> {
                    int[] a = relative(op, "start", size), b = relative(op, "end", size);
                    min = new int[]{Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.min(a[2], b[2])};
                    max = new int[]{Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.max(a[2], b[2])};
                    state = kind.equals("clear") ? net.minecraft.world.level.block.Blocks.AIR.defaultBlockState() : parseState(op.get("block").getAsString(), properties);
                }
                default -> throw new IllegalArgumentException("Unknown patch op '" + kind + "'; use set, fill or clear");
            }
            total += (long) (max[0] - min[0] + 1) * (max[1] - min[1] + 1) * (max[2] - min[2] + 1);
            if (total > MAX_PATCH_POSITIONS) throw new IllegalArgumentException("At most " + MAX_PATCH_POSITIONS + " positions per patch call; split it or resubmit the structure");
            changes.add(new Change(min, max, state));
        }
        var level = server.overworld(); int changed = 0;
        for (Change c : changes) {
            for (BlockPos rel : BlockPos.betweenClosed(c.min[0], c.min[1], c.min[2], c.max[0], c.max[1], c.max[2])) {
                BlockPos world = ORIGIN.offset(rel);
                if (!level.getBlockState(world).equals(c.state) || level.getBlockEntity(world) != null) {
                    level.setBlock(world, c.state, PATCH_FLAGS); changed++;
                }
                patched.add(rel.asLong());
            }
        }
        dirty = true; patchCount++;
        JsonObject out = new JsonObject();
        out.addProperty("operations", changes.size()); out.addProperty("positions", total); out.addProperty("changed", changed);
        out.addProperty("dirty", true); out.addProperty("patches", patchCount);
        out.addProperty("note", "Blocks changed live. Call snapshot_structure before export so the revision NBT includes these edits.");
        return out;
    }
    /**
     * Read the live world back into structure NBT. Positions come from the revision's own records plus every patched
     * position, so unspecified space stays unspecified (sparse) and patched air is kept as explicit air.
     */
    public static CompoundTag snapshot(Path current) throws Exception {
        requireLab();
        if (previousSize == null) throw new IllegalStateException("No placed structure to snapshot");
        CompoundTag source = NbtIo.readCompressed(current, NbtAccounter.create(256L * 1024 * 1024));
        var positions = new it.unimi.dsi.fastutil.longs.LongLinkedOpenHashSet();
        for (Tag entry : source.getList("blocks", Tag.TAG_COMPOUND)) {
            ListTag p = ((CompoundTag) entry).getList("pos", Tag.TAG_INT);
            positions.add(BlockPos.asLong(p.getInt(0), p.getInt(1), p.getInt(2)));
        }
        positions.addAll(patched);
        if (positions.size() > MAX_BLOCKS) throw new IllegalArgumentException("Snapshot would contain more than " + MAX_BLOCKS + " block records");
        var level = server.overworld();
        Map<BlockState, Integer> ids = new LinkedHashMap<>(); ListTag palette = new ListTag(), blocks = new ListTag();
        var iterator = positions.iterator();
        while (iterator.hasNext()) {
            BlockPos rel = BlockPos.of(iterator.nextLong()), world = ORIGIN.offset(rel);
            BlockState state = level.getBlockState(world);
            int id = ids.computeIfAbsent(state, s -> { palette.add(NbtUtils.writeBlockState(s)); return palette.size() - 1; });
            CompoundTag b = new CompoundTag(); ListTag pos = new ListTag();
            pos.add(IntTag.valueOf(rel.getX())); pos.add(IntTag.valueOf(rel.getY())); pos.add(IntTag.valueOf(rel.getZ()));
            b.put("pos", pos); b.putInt("state", id);
            var entity = level.getBlockEntity(world);
            if (entity != null) b.put("nbt", entity.saveWithId(level.registryAccess()));
            blocks.add(b);
        }
        CompoundTag out = new CompoundTag(); ListTag size = new ListTag();
        for (int n : previousSize) size.add(IntTag.valueOf(n));
        ListTag entities = new ListTag();
        var box = new net.minecraft.world.phys.AABB(ORIGIN.getX(), ORIGIN.getY(), ORIGIN.getZ(), ORIGIN.getX() + previousSize[0], ORIGIN.getY() + previousSize[1], ORIGIN.getZ() + previousSize[2]);
        for (var e : level.getEntitiesOfClass(net.minecraft.world.entity.Entity.class, box, e -> !(e instanceof net.minecraft.world.entity.player.Player) && e.getType().canSerialize())) {
            CompoundTag nbt = new CompoundTag();
            if (!e.save(nbt)) continue;
            nbt.remove("UUID");
            CompoundTag info = new CompoundTag(); ListTag p = new ListTag(), bp = new ListTag();
            p.add(DoubleTag.valueOf(e.getX() - ORIGIN.getX())); p.add(DoubleTag.valueOf(e.getY() - ORIGIN.getY())); p.add(DoubleTag.valueOf(e.getZ() - ORIGIN.getZ()));
            BlockPos at = e.blockPosition().subtract(ORIGIN);
            bp.add(IntTag.valueOf(at.getX())); bp.add(IntTag.valueOf(at.getY())); bp.add(IntTag.valueOf(at.getZ()));
            info.put("pos", p); info.put("blockPos", bp); info.put("nbt", nbt); entities.add(info);
        }
        out.put("size", size); out.put("palette", palette); out.put("blocks", blocks); out.put("entities", entities);
        out.putInt("DataVersion", net.minecraft.SharedConstants.getCurrentVersion().getDataVersion().getVersion());
        return out;
    }
}
