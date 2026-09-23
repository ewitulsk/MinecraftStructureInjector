package dev.structurelab;

import com.google.gson.*;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.locale.Language;
import net.minecraft.nbt.CompoundTag;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.tags.TagKey;
import net.minecraft.world.level.block.Block;
import net.minecraft.world.level.block.entity.BlockEntity;
import net.minecraft.world.level.block.entity.BlockEntityType;
import net.minecraft.world.level.block.state.BlockState;
import net.neoforged.fml.ModList;
import java.lang.reflect.Method;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;

/**
 * Registry introspection for the loaded mod set: what an agent can build with, and how each block entity survives
 * a Create schematic print. Create is optional; its schematic API is reached reflectively.
 */
public final class LabCatalog {
    static final TagKey<Block> SAFE_NBT = TagKey.create(Registries.BLOCK, ResourceLocation.fromNamespaceAndPath("create", "safe_nbt"));
    /** Raw datapack folders worth handing to an agent: physics mass/friction, fuels, and similar data-driven rules. */
    static final List<String> DATA_FOLDERS = List.of("physics_block_properties", "floating_materials", "thruster_fuels");

    /** Hash of the loaded mod ids and versions; the catalog cache key. */
    public static String modSetHash() throws Exception {
        var ids = new TreeMap<String, String>();
        ModList.get().getMods().forEach(m -> ids.put(m.getModId(), m.getVersion().toString()));
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(ids.toString().getBytes())).substring(0, 16);
    }

    public static JsonObject build(Path directory) throws Exception {
        var server = LabSession.server;
        if (server == null) throw new IllegalStateException("No world is open");
        String hash = modSetHash();
        Path out = directory.resolve("catalog-" + hash + ".json");
        JsonObject root = new JsonObject();
        root.addProperty("mod_set", hash);
        root.addProperty("minecraft", net.minecraft.SharedConstants.getCurrentVersion().getName());
        JsonObject mods = new JsonObject();
        for (var m : ModList.get().getMods()) {
            JsonObject j = new JsonObject();
            j.addProperty("name", m.getDisplayName()); j.addProperty("version", m.getVersion().toString());
            j.addProperty("file", m.getOwningFile().getFile().getFileName());
            JsonArray deps = new JsonArray();
            m.getDependencies().forEach(d -> { if (d.getType() == net.neoforged.neoforgespi.language.IModInfo.DependencyType.REQUIRED) deps.add(d.getModId()); });
            j.add("requires", deps);
            j.addProperty("description", m.getDescription().strip());
            mods.add(m.getModId(), j);
        }
        root.add("mods", mods);
        var level = server.overworld();
        var lang = Language.getInstance();
        Map<Block, List<BlockEntityType<?>>> entityTypes = new HashMap<>();
        for (var type : BuiltInRegistries.BLOCK_ENTITY_TYPE)
            for (Block b : BuiltInRegistries.BLOCK) if (type.isValid(b.defaultBlockState())) entityTypes.computeIfAbsent(b, k -> new ArrayList<>()).add(type);
        JsonObject blocks = new JsonObject();
        for (var entry : BuiltInRegistries.BLOCK.entrySet()) {
            Block block = entry.getValue(); ResourceLocation id = entry.getKey().location();
            JsonObject j = new JsonObject();
            j.addProperty("name", lang.getOrDefault(block.getDescriptionId()));
            JsonObject props = new JsonObject();
            block.getStateDefinition().getProperties().forEach(p -> props.add(p.getName(), LabBridge.GSON.toJsonTree(values(p))));
            if (props.size() > 0) j.add("properties", props);
            BlockState state = block.defaultBlockState();
            JsonObject defaults = new JsonObject();
            state.getValues().forEach((p, v) -> defaults.addProperty(p.getName(), nameOf(p, v)));
            if (defaults.size() > 0) j.add("default", defaults);
            var item = block.asItem();
            if (item != net.minecraft.world.item.Items.AIR) j.addProperty("item", BuiltInRegistries.ITEM.getKey(item).toString());
            JsonArray tags = new JsonArray(); state.getTags().forEach(t -> tags.add(t.location().toString()));
            if (!tags.isEmpty()) j.add("tags", tags);
            StringBuilder tooltip = new StringBuilder();
            for (String suffix : new String[]{".tooltip.summary", ".tooltip.condition1", ".tooltip.behaviour1", ".tooltip.condition2", ".tooltip.behaviour2", ".tooltip.condition3", ".tooltip.behaviour3"})
                if (lang.has(block.getDescriptionId() + suffix)) tooltip.append(lang.getOrDefault(block.getDescriptionId() + suffix).replace("_", "")).append(' ');
            if (tooltip.length() > 0) j.addProperty("tooltip", tooltip.toString().strip());
            var types = entityTypes.get(block);
            if (types != null) {
                JsonObject be = new JsonObject();
                be.addProperty("type", BuiltInRegistries.BLOCK_ENTITY_TYPE.getKey(types.getFirst()).toString());
                BlockEntity instance = null;
                try { instance = types.getFirst().create(BlockPos.ZERO, state); } catch (Throwable ignored) {}
                if (instance != null) be.addProperty("class", instance.getClass().getName());
                be.addProperty("schematic", schematicPolicy(state, types.getFirst(), instance));
                j.add("block_entity", be);
            }
            blocks.add(id.toString(), j);
        }
        root.add("blocks", blocks);
        JsonObject items = new JsonObject();
        for (var entry : BuiltInRegistries.ITEM.entrySet()) {
            var item = entry.getValue();
            if (item instanceof net.minecraft.world.item.BlockItem) continue;
            items.addProperty(entry.getKey().location().toString(), lang.getOrDefault(item.getDescriptionId()));
        }
        root.add("items", items);
        JsonObject entities = new JsonObject();
        for (var entry : BuiltInRegistries.ENTITY_TYPE.entrySet()) entities.addProperty(entry.getKey().location().toString(), lang.getOrDefault(entry.getValue().getDescriptionId()));
        root.add("entities", entities);
        JsonObject data = new JsonObject();
        for (String folder : DATA_FOLDERS) {
            JsonObject files = new JsonObject();
            for (var res : server.getResourceManager().listResources(folder, p -> p.getPath().endsWith(".json")).entrySet()) {
                try (var reader = res.getValue().openAsReader()) { files.add(res.getKey().toString(), JsonParser.parseReader(reader)); }
                catch (Exception e) { files.addProperty(res.getKey().toString(), "unreadable: " + e.getMessage()); }
            }
            data.add(folder, files);
        }
        root.add("data", data);
        Files.createDirectories(directory);
        Path temp = out.resolveSibling(out.getFileName() + ".tmp");
        Files.writeString(temp, new Gson().toJson(root));
        Files.move(temp, out, StandardCopyOption.REPLACE_EXISTING);
        JsonObject result = new JsonObject();
        result.addProperty("path", out.toString()); result.addProperty("mod_set", hash);
        result.addProperty("mods", mods.size()); result.addProperty("blocks", blocks.size()); result.addProperty("items", items.size());
        return result;
    }
    @SuppressWarnings({"unchecked", "rawtypes"})
    static List<String> values(net.minecraft.world.level.block.state.properties.Property p) { List<String> out = new ArrayList<>(); for (Object v : p.getPossibleValues()) out.add(p.getName((Comparable) v)); return out; }
    @SuppressWarnings({"unchecked", "rawtypes"})
    static String nameOf(net.minecraft.world.level.block.state.properties.Property p, Comparable v) { return p.getName(v); }

    /**
     * How Create's schematicannon treats this block entity: "full" (safe_nbt tag), "writer" (registered safe writer),
     * "partial" (PartialSafeNBT: only safe behaviours such as filters, scroll values and frequencies), or "dropped".
     */
    static String schematicPolicy(BlockState state, BlockEntityType<?> type, BlockEntity instance) {
        if (state.is(SAFE_NBT)) return "full";
        try {
            Class<?> registry = Class.forName("com.simibubi.create.api.schematic.nbt.SafeNbtWriterRegistry");
            Object simple = registry.getField("REGISTRY").get(null);
            Method get = Class.forName("com.simibubi.create.api.registry.SimpleRegistry").getMethod("get", Object.class);
            if (get.invoke(simple, type) != null) return "writer";
            Class<?> partial = Class.forName("com.simibubi.create.api.schematic.nbt.PartialSafeNBT");
            if (instance != null && partial.isInstance(instance)) return "partial";
        } catch (ClassNotFoundException e) { return "no_create"; }
        catch (Throwable ignored) {}
        return "dropped";
    }

    /**
     * Outline shapes (block-local AABBs) of every state of the given blocks, skipping waterlogged variants. Used to
     * build exact shape libraries (e.g. for compiling a sculpted surface into copycat blocks).
     */
    public static JsonObject shapes(JsonArray blocks) {
        JsonObject out = new JsonObject();
        var getter = net.minecraft.world.level.EmptyBlockGetter.INSTANCE;
        for (JsonElement e : blocks) {
            ResourceLocation id = ResourceLocation.parse(e.getAsString());
            if (!BuiltInRegistries.BLOCK.containsKey(id)) throw new IllegalArgumentException("Unknown block " + id);
            Block block = BuiltInRegistries.BLOCK.get(id);
            JsonArray states = new JsonArray();
            for (BlockState state : block.getStateDefinition().getPossibleStates()) {
                if (state.hasProperty(net.minecraft.world.level.block.state.properties.BlockStateProperties.WATERLOGGED)
                    && state.getValue(net.minecraft.world.level.block.state.properties.BlockStateProperties.WATERLOGGED)) continue;
                if (states.size() >= 4096) break;
                JsonObject j = new JsonObject(), props = new JsonObject();
                state.getValues().forEach((p, v) -> props.addProperty(p.getName(), nameOf(p, v)));
                j.add("properties", props);
                JsonArray boxes = new JsonArray();
                for (var box : state.getShape(getter, BlockPos.ZERO).toAabbs())
                    boxes.add(LabBridge.GSON.toJsonTree(new double[]{box.minX, box.minY, box.minZ, box.maxX, box.maxY, box.maxZ}));
                j.add("boxes", boxes);
                states.add(j);
            }
            out.add(id.toString(), states);
        }
        return out;
    }

    /**
     * Run Create's own schematic-print filter on every placed block entity and report which NBT keys a
     * schematicannon (or creative schematic placement) would drop.
     */
    public static JsonObject fidelity() throws Exception {
        LabSession.requireLab();
        if (LabSession.previousSize == null) throw new IllegalStateException("Place a structure first");
        Method prepare;
        try { prepare = Class.forName("com.simibubi.create.foundation.utility.BlockHelper").getMethod("prepareBlockEntityData", net.minecraft.world.level.Level.class, BlockState.class, BlockEntity.class); }
        catch (ClassNotFoundException e) { throw new IllegalStateException("Create is not loaded"); }
        var level = LabSession.server.overworld(); var o = LabSession.ORIGIN; int[] s = LabSession.previousSize;
        Map<String, JsonObject> byBlock = new TreeMap<>(); int total = 0, lossy = 0;
        for (BlockPos p : BlockPos.betweenClosed(o, o.offset(s[0] - 1, s[1] - 1, s[2] - 1))) {
            BlockEntity be = level.getBlockEntity(p);
            if (be == null) continue;
            total++;
            BlockState state = level.getBlockState(p);
            CompoundTag full = be.saveWithFullMetadata(level.registryAccess());
            CompoundTag kept = (CompoundTag) prepare.invoke(null, level, state, be);
            Set<String> lost = new TreeSet<>(full.getAllKeys());
            lost.removeAll(Set.of("id", "x", "y", "z", "components"));
            if (kept != null) for (String k : kept.getAllKeys()) if (Objects.equals(kept.get(k), full.get(k))) lost.remove(k);
            // Kinetic network state is recomputed on load; it is never a fidelity loss.
            lost.removeAll(Set.of("Speed", "Network", "Source", "NeedsSpeedUpdate", "Sequence", "LastKnownPosition"));
            String id = BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString();
            JsonObject j = byBlock.computeIfAbsent(id, k -> { JsonObject n = new JsonObject(); n.addProperty("count", 0); n.add("lost_keys", new JsonArray()); n.addProperty("policy", schematicPolicy(state, be.getType(), be)); return n; });
            j.addProperty("count", j.get("count").getAsInt() + 1);
            JsonArray keys = j.getAsJsonArray("lost_keys");
            for (String k : lost) if (!keys.contains(new JsonPrimitive(k))) keys.add(k);
            if (!lost.isEmpty()) { lossy++; if (!j.has("example")) j.add("example", LabBridge.GSON.toJsonTree(new int[]{p.getX() - o.getX(), p.getY() - o.getY(), p.getZ() - o.getZ()})); }
        }
        JsonObject out = new JsonObject();
        out.addProperty("block_entities", total); out.addProperty("lossy", lossy);
        JsonObject blocks = new JsonObject(); byBlock.forEach(blocks::add); out.add("blocks", blocks);
        return out;
    }
}
