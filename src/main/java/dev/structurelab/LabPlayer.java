package dev.structurelab;

import com.google.gson.*;
import net.minecraft.client.Minecraft;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Direction;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.world.InteractionHand;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.ClipContext;
import net.minecraft.world.level.GameType;
import net.minecraft.world.phys.*;
import org.lwjgl.glfw.GLFW;
import java.util.*;
import java.util.concurrent.*;

/**
 * Drive the hidden client's own player like a survival user: real client-side right-clicks (which mods such as
 * the linked typewriter handle client-first) and real keyboard events through Minecraft's KeyboardHandler.
 */
public final class LabPlayer {
    static final Set<Integer> held = ConcurrentHashMap.newKeySet();

    static <T> T onClient(Callable<T> fn) throws Exception {
        CompletableFuture<T> out = new CompletableFuture<>();
        Minecraft.getInstance().execute(() -> { try { out.complete(fn.call()); } catch (Throwable e) { out.completeExceptionally(e); } });
        return out.get(30, TimeUnit.SECONDS);
    }
    static net.minecraft.server.level.ServerPlayer serverPlayer() {
        return LabSession.server.getPlayerList().getPlayers().stream().findFirst().orElseThrow(() -> new IllegalStateException("Player not connected"));
    }
    static void requireHidden() { if (!Boolean.getBoolean("structurelab.hiddenClient")) throw new IllegalStateException("Player simulation requires an isolated hidden client"); }

    /** Server side: game mode, pose (feet position relative to origin), and main-hand item. */
    public static JsonObject setup(JsonObject request) {
        LabSession.requireLab(); requireHidden();
        var player = serverPlayer(); var o = LabSession.ORIGIN;
        if (request.has("mode")) player.setGameMode(GameType.byName(request.get("mode").getAsString(), GameType.SURVIVAL));
        if (request.has("pos")) {
            double[] p = LabSim.vec(request.getAsJsonArray("pos"));
            float yaw = request.has("yaw") ? request.get("yaw").getAsFloat() : player.getYRot(), pitch = request.has("pitch") ? request.get("pitch").getAsFloat() : player.getXRot();
            if (player.isPassenger()) player.stopRiding();
            player.teleportTo(LabSession.server.overworld(), o.getX() + p[0], o.getY() + p[1], o.getZ() + p[2], Set.of(), yaw, pitch);
            player.setDeltaMovement(Vec3.ZERO);
        }
        if (request.has("item")) {
            String id = request.get("item").getAsString();
            ItemStack stack = id.isEmpty() ? ItemStack.EMPTY : new ItemStack(BuiltInRegistries.ITEM.get(ResourceLocation.parse(id)), request.has("count") ? request.get("count").getAsInt() : 1);
            if (!id.isEmpty() && stack.isEmpty()) throw new IllegalArgumentException("Unknown item " + id);
            player.setItemInHand(InteractionHand.MAIN_HAND, stack);
        }
        if (request.has("dismount") && request.get("dismount").getAsBoolean()) player.stopRiding();
        return state();
    }
    public static JsonObject state() {
        var player = serverPlayer(); var o = LabSession.ORIGIN; JsonObject out = new JsonObject();
        out.add("pos", LabBridge.GSON.toJsonTree(new double[]{player.getX() - o.getX(), player.getY() - o.getY(), player.getZ() - o.getZ()}));
        out.addProperty("yaw", player.getYRot()); out.addProperty("pitch", player.getXRot());
        out.addProperty("mode", player.gameMode.getGameModeForPlayer().getName());
        out.addProperty("item", BuiltInRegistries.ITEM.getKey(player.getMainHandItem().getItem()).toString());
        out.addProperty("item_count", player.getMainHandItem().getCount());
        if (player.getVehicle() != null) out.addProperty("vehicle", BuiltInRegistries.ENTITY_TYPE.getKey(player.getVehicle().getType()).toString());
        out.addProperty("reach", player.blockInteractionRange());
        return out;
    }

    /**
     * Survival reach check for a block face: eye within block_interaction_range of the aimed point and an
     * unobstructed line of sight (the first block the eye ray hits is the target). Uses the current player pose.
     */
    public static JsonObject reach(JsonObject request) {
        LabSession.requireLab();
        var player = serverPlayer(); var level = LabSession.server.overworld();
        var o = request.has("absolute") && request.get("absolute").getAsBoolean() ? BlockPos.ZERO : LabSession.ORIGIN;
        JsonArray p = request.getAsJsonArray("pos");
        BlockPos pos = o.offset(p.get(0).getAsInt(), p.get(1).getAsInt(), p.get(2).getAsInt());
        Vec3 eye = player.getEyePosition();
        Vec3 aim = request.has("hit") ? new Vec3(o.getX() + LabSim.vec(request.getAsJsonArray("hit"))[0], o.getY() + LabSim.vec(request.getAsJsonArray("hit"))[1], o.getZ() + LabSim.vec(request.getAsJsonArray("hit"))[2]) : closestPoint(level, pos, eye);
        double distance = eye.distanceTo(aim);
        BlockHitResult hit = level.clip(new ClipContext(eye, aim.add(aim.subtract(eye).normalize().scale(0.01)), ClipContext.Block.OUTLINE, ClipContext.Fluid.NONE, player));
        boolean sight = hit.getType() == HitResult.Type.BLOCK && hit.getBlockPos().equals(pos);
        JsonObject out = new JsonObject();
        out.addProperty("distance", distance); out.addProperty("range", player.blockInteractionRange());
        out.addProperty("in_range", distance <= player.blockInteractionRange()); out.addProperty("line_of_sight", sight);
        if (!sight && hit.getType() == HitResult.Type.BLOCK) {
            BlockPos b = hit.getBlockPos().subtract(o);
            out.add("blocked_by", LabBridge.GSON.toJsonTree(new int[]{b.getX(), b.getY(), b.getZ()}));
            out.addProperty("blocked_by_state", level.getBlockState(hit.getBlockPos()).toString());
        }
        out.addProperty("reachable", sight && distance <= player.blockInteractionRange());
        return out;
    }
    static Vec3 closestPoint(net.minecraft.world.level.Level level, BlockPos pos, Vec3 eye) {
        var shape = level.getBlockState(pos).getShape(level, pos);
        if (shape.isEmpty()) return Vec3.atCenterOf(pos);
        Vec3 best = null; double bestD = Double.MAX_VALUE;
        for (AABB box : shape.toAabbs()) {
            AABB b = box.move(pos);
            Vec3 c = new Vec3(Math.clamp(eye.x, b.minX + 0.02, b.maxX - 0.02), Math.clamp(eye.y, b.minY + 0.02, b.maxY - 0.02), Math.clamp(eye.z, b.minZ + 0.02, b.maxZ - 0.02));
            double d = c.distanceToSqr(eye); if (d < bestD) { bestD = d; best = c; }
        }
        return best;
    }

    /** Client side: right-click a block face as the local player (MultiPlayerGameMode.useItemOn). */
    public static JsonObject use(JsonObject request) throws Exception {
        requireHidden();
        JsonArray p = request.getAsJsonArray("pos");
        Direction face = Direction.byName(request.has("face") ? request.get("face").getAsString() : "up");
        if (face == null) throw new IllegalArgumentException("face must be up/down/north/south/east/west");
        boolean sneak = request.has("sneak") && request.get("sneak").getAsBoolean();
        // absolute=true addresses blocks by world (or Sable plot) coordinates, e.g. a seat inside a physics body.
        var o = request.has("absolute") && request.get("absolute").getAsBoolean() ? BlockPos.ZERO : LabSession.ORIGIN;
        BlockPos pos = o.offset(p.get(0).getAsInt(), p.get(1).getAsInt(), p.get(2).getAsInt());
        Vec3 hitVec = request.has("hit") ? new Vec3(o.getX() + LabSim.vec(request.getAsJsonArray("hit"))[0], o.getY() + LabSim.vec(request.getAsJsonArray("hit"))[1], o.getZ() + LabSim.vec(request.getAsJsonArray("hit"))[2])
            : Vec3.atCenterOf(pos).add(Vec3.atLowerCornerOf(face.getNormal()).scale(0.5));
        return onClient(() -> {
            var mc = Minecraft.getInstance();
            if (mc.player == null || mc.gameMode == null) throw new IllegalStateException("No client player");
            mc.player.setShiftKeyDown(sneak);
            var result = mc.gameMode.useItemOn(mc.player, InteractionHand.MAIN_HAND, new BlockHitResult(hitVec, face, pos, false));
            if (result.shouldSwing()) mc.player.swing(InteractionHand.MAIN_HAND);
            mc.player.setShiftKeyDown(false);
            JsonObject out = new JsonObject(); out.addProperty("result", result.toString()); out.addProperty("consumes", result.consumesAction());
            out.addProperty("screen", mc.screen == null ? null : mc.screen.getClass().getName());
            return out;
        });
    }

    /**
     * Client side, the faithful path: turn the player to look at an absolute world point, let the game's own
     * crosshair pick decide what is under it (Sable includes physics bodies), and right-click only if the pick
     * lands on the expected block. Proves a real player standing there could see and click the target.
     */
    public static JsonObject aim(JsonObject request) throws Exception {
        requireHidden();
        double[] t = LabSim.vec(request.getAsJsonArray("point"));
        JsonArray e = request.getAsJsonArray("expect");
        BlockPos expect = new BlockPos(e.get(0).getAsInt(), e.get(1).getAsInt(), e.get(2).getAsInt());
        boolean doUse = !request.has("use") || request.get("use").getAsBoolean();
        boolean sneak = request.has("sneak") && request.get("sneak").getAsBoolean();
        return onClient(() -> {
            var mc = Minecraft.getInstance(); var player = mc.player;
            if (player == null || mc.gameMode == null) throw new IllegalStateException("No client player");
            Vec3 eye = player.getEyePosition(), to = new Vec3(t[0], t[1], t[2]).subtract(eye);
            float yaw = (float) Math.toDegrees(Math.atan2(-to.x, to.z)), pitch = (float) -Math.toDegrees(Math.atan2(to.y, Math.hypot(to.x, to.z)));
            player.setYRot(yaw); player.setXRot(pitch); player.yRotO = yaw; player.xRotO = pitch;
            mc.gameRenderer.pick(1.0f);
            JsonObject out = new JsonObject();
            out.addProperty("distance", to.length()); out.addProperty("yaw", yaw); out.addProperty("pitch", pitch);
            var hit = mc.hitResult;
            out.addProperty("hit_type", hit == null ? "none" : hit.getType().toString());
            boolean onTarget = false;
            if (hit instanceof BlockHitResult bh && hit.getType() == HitResult.Type.BLOCK) {
                BlockPos hp = bh.getBlockPos();
                out.add("hit_pos", LabBridge.GSON.toJsonTree(new int[]{hp.getX(), hp.getY(), hp.getZ()}));
                out.addProperty("hit_state", mc.level.getBlockState(hp).toString());
                onTarget = hp.equals(expect);
                if (onTarget && doUse) {
                    player.setShiftKeyDown(sneak);
                    var result = mc.gameMode.useItemOn(player, InteractionHand.MAIN_HAND, bh);
                    // As in the game: a block that does nothing with the click leaves it to the held item.
                    if (!result.consumesAction() && result != net.minecraft.world.InteractionResult.FAIL && !player.getMainHandItem().isEmpty())
                        result = mc.gameMode.useItem(player, InteractionHand.MAIN_HAND);
                    if (result.shouldSwing()) player.swing(InteractionHand.MAIN_HAND);
                    player.setShiftKeyDown(false);
                    out.addProperty("result", result.toString());
                }
            } else if (hit instanceof net.minecraft.world.phys.EntityHitResult eh) {
                out.addProperty("hit_entity", BuiltInRegistries.ENTITY_TYPE.getKey(eh.getEntity().getType()).toString());
            }
            out.addProperty("on_target", onTarget);
            return out;
        });
    }

    /** Client side: press or release keys through KeyboardHandler, exactly as GLFW would deliver them. */
    public static JsonObject key(JsonObject request) throws Exception {
        requireHidden();
        String action = request.get("action").getAsString();
        List<Integer> keys = new ArrayList<>();
        for (JsonElement k : request.getAsJsonArray("keys")) keys.add(k.getAsInt());
        return onClient(() -> {
            var mc = Minecraft.getInstance(); long window = mc.getWindow().getWindow();
            for (int k : keys) {
                switch (action) {
                    case "press" -> { mc.keyboardHandler.keyPress(window, k, GLFW.glfwGetKeyScancode(k), GLFW.GLFW_PRESS, 0); held.add(k); }
                    case "release" -> { mc.keyboardHandler.keyPress(window, k, GLFW.glfwGetKeyScancode(k), GLFW.GLFW_RELEASE, 0); held.remove(k); }
                    case "tap" -> { mc.keyboardHandler.keyPress(window, k, GLFW.glfwGetKeyScancode(k), GLFW.GLFW_PRESS, 0); mc.keyboardHandler.keyPress(window, k, GLFW.glfwGetKeyScancode(k), GLFW.GLFW_RELEASE, 0); }
                    default -> throw new IllegalArgumentException("action must be press, release or tap");
                }
            }
            JsonObject out = new JsonObject(); out.add("held", LabBridge.GSON.toJsonTree(held)); return out;
        });
    }
}
