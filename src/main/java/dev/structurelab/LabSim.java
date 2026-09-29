package dev.structurelab;

import com.google.gson.*;
import net.minecraft.commands.CommandSource;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.network.chat.Component;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.phys.AABB;
import net.minecraft.world.phys.Vec3;
import java.util.*;

/**
 * Simulation control for mechanical and physics builds: the lab stays frozen for inspection, and these operations
 * run or step the game, execute allowlisted mod commands and read entities. Server-thread-only.
 */
public final class LabSim {
    /**
     * Command roots the bridge may run. Vanilla roots are limited to ones that cannot touch files or other worlds;
     * mod roots are the physics/vehicle tooling needed to assemble and spawn test vehicles.
     */
    static final Set<String> COMMAND_ROOTS = Set.of("sable", "aerotoolgun", "simulated", "tick", "data", "execute", "summon", "kill", "tp", "teleport", "setblock", "fill", "clone", "give", "clear", "effect", "gamemode", "time", "gamerule", "ride", "item", "place");

    public static JsonObject tick(JsonObject request) {
        LabSession.requireLab();
        var manager = LabSession.server.tickRateManager();
        String action = request.get("action").getAsString();
        switch (action) {
            case "freeze" -> manager.setFrozen(true);
            case "unfreeze" -> manager.setFrozen(false);
            case "step" -> {
                int ticks = request.has("ticks") ? request.get("ticks").getAsInt() : 1;
                if (ticks < 1 || ticks > 12000) throw new IllegalArgumentException("Step 1 to 12000 ticks");
                if (!manager.isFrozen()) manager.setFrozen(true);
                if (!manager.stepGameIfPaused(ticks)) throw new IllegalStateException("Could not step the frozen game");
            }
            case "status" -> {}
            default -> throw new IllegalArgumentException("Tick action must be freeze, unfreeze, step or status");
        }
        return tickState();
    }
    static JsonObject tickState() {
        var manager = LabSession.server.tickRateManager();
        JsonObject out = new JsonObject();
        out.addProperty("frozen", manager.isFrozen()); out.addProperty("stepping", manager.isSteppingForward());
        out.addProperty("tick_rate", manager.tickrate()); out.addProperty("game_time", LabSession.server.overworld().getGameTime());
        return out;
    }

    /** Run one allowlisted command at permission level 4, positioned at the lab origin, and return its chat output. */
    public static JsonObject command(String command) {
        LabSession.requireLab();
        String line = command.startsWith("/") ? command.substring(1) : command;
        String root = line.split("\\s+", 2)[0];
        if (!COMMAND_ROOTS.contains(root)) throw new IllegalArgumentException("Command root '" + root + "' is not allowlisted: " + new TreeSet<>(COMMAND_ROOTS));
        if (root.equals("execute") && line.matches(".*\\brun\\s+(?!(" + String.join("|", COMMAND_ROOTS) + ")\\b).*"))
            throw new IllegalArgumentException("execute ... run must also use an allowlisted command");
        List<String> messages = new ArrayList<>();
        CommandSource sink = new CommandSource() {
            @Override public void sendSystemMessage(Component message) { messages.add(message.getString()); }
            @Override public boolean acceptsSuccess() { return true; }
            @Override public boolean acceptsFailure() { return true; }
            @Override public boolean shouldInformAdmins() { return false; }
        };
        var level = LabSession.server.overworld();
        var player = LabSession.server.getPlayerList().getPlayers().stream().findFirst();
        CommandSourceStack source = new CommandSourceStack(sink, Vec3.atLowerCornerOf(LabSession.ORIGIN), net.minecraft.world.phys.Vec2.ZERO, level, 4,
                "StructureLab", Component.literal("StructureLab"), LabSession.server, player.orElse(null));
        int[] result = {0};
        source = source.withCallback((success, value) -> result[0] = success ? Math.max(1, value) : 0);
        LabSession.server.getCommands().performPrefixedCommand(source, line);
        JsonObject out = new JsonObject();
        out.addProperty("command", line); out.addProperty("result", result[0]);
        out.add("output", LabBridge.GSON.toJsonTree(messages));
        return out;
    }

    /** Every usage line of an allowlisted command root, from the live Brigadier tree. */
    public static JsonObject usage(String root) {
        LabSession.requireLab();
        if (!COMMAND_ROOTS.contains(root)) throw new IllegalArgumentException("Command root '" + root + "' is not allowlisted");
        var dispatcher = LabSession.server.getCommands().getDispatcher();
        var node = dispatcher.getRoot().getChild(root);
        if (node == null) throw new IllegalArgumentException("No command /" + root + " is registered");
        var source = LabSession.server.createCommandSourceStack().withPermission(4);
        JsonArray lines = new JsonArray();
        for (String line : dispatcher.getAllUsage(node, source, false)) lines.add(root + " " + line);
        JsonObject out = new JsonObject(); out.add("usage", lines); return out;
    }

    /** Entities intersecting a box relative to the lab origin (default: the placed bounds, grown by a margin). */
    public static JsonObject entities(JsonObject request) {
        LabSession.requireLab();
        double[] min, max;
        if (request.has("min")) { min = vec(request.getAsJsonArray("min")); max = vec(request.getAsJsonArray("max")); }
        else {
            int[] s = LabSession.previousSize == null ? new int[]{64, 64, 64} : LabSession.previousSize;
            min = new double[]{-16, -16, -16}; max = new double[]{s[0] + 16, s[1] + 16, s[2] + 16};
        }
        boolean withNbt = request.has("nbt") && request.get("nbt").getAsBoolean();
        var o = LabSession.ORIGIN;
        AABB box = new AABB(o.getX() + min[0], o.getY() + min[1], o.getZ() + min[2], o.getX() + max[0], o.getY() + max[1], o.getZ() + max[2]);
        JsonArray list = new JsonArray();
        for (Entity e : LabSession.server.overworld().getEntitiesOfClass(Entity.class, box, e -> true)) {
            JsonObject j = new JsonObject();
            j.addProperty("type", BuiltInRegistries.ENTITY_TYPE.getKey(e.getType()).toString());
            j.addProperty("uuid", e.getStringUUID());
            j.add("pos", LabBridge.GSON.toJsonTree(new double[]{e.getX() - o.getX(), e.getY() - o.getY(), e.getZ() - o.getZ()}));
            j.addProperty("yaw", e.getYRot());
            if (e.getVehicle() != null) j.addProperty("vehicle", e.getVehicle().getStringUUID());
            if (!e.getPassengers().isEmpty()) j.add("passengers", LabBridge.GSON.toJsonTree(e.getPassengers().stream().map(Entity::getStringUUID).toList()));
            if (withNbt) { var tag = new net.minecraft.nbt.CompoundTag(); e.saveWithoutId(tag); j.addProperty("nbt", tag.toString()); }
            list.add(j);
        }
        JsonObject out = new JsonObject(); out.add("entities", list); out.addProperty("count", list.size());
        return out;
    }

    /** Block entity NBT at relative positions, as SNBT; the authoritative check that mod data loaded as authored. */
    public static JsonObject blockEntities(JsonArray positions, boolean absolute) {
        LabSession.requireLab();
        if (positions.size() > 256) throw new IllegalArgumentException("At most 256 positions");
        var level = LabSession.server.overworld(); JsonObject out = new JsonObject();
        for (JsonElement e : positions) {
            JsonArray p = e.getAsJsonArray();
            BlockPos pos = new BlockPos(p.get(0).getAsInt(), p.get(1).getAsInt(), p.get(2).getAsInt());
            if (!absolute) pos = LabSession.ORIGIN.offset(pos);
            var be = level.getBlockEntity(pos);
            out.addProperty(p.toString(), be == null ? null : be.saveWithFullMetadata(level.registryAccess()).toString());
        }
        return out;
    }

    static double[] vec(JsonArray a) {
        if (a == null || a.size() != 3) throw new IllegalArgumentException("Expected [x,y,z]");
        double[] v = new double[3];
        for (int i = 0; i < 3; i++) { v[i] = a.get(i).getAsDouble(); if (!Double.isFinite(v[i]) || Math.abs(v[i]) > 30_000_000) throw new IllegalArgumentException("Coordinates out of range"); }
        return v;
    }
}
