package dev.structurelab;

import com.google.gson.JsonObject;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.item.ItemStack;

/** Optional native Create test entry points, restricted to the isolated lab world. */
public final class LabCreate {
    public static JsonObject test(JsonObject request) throws Exception {
        LabSession.requireLab();
        String action = request.get("action").getAsString();
        if (action.equals("creative_print")) {
            ServerPlayer player = LabSession.server.getPlayerList().getPlayers().getFirst();
            ItemStack stack = ItemStack.parse(LabSession.server.registryAccess(),
                    net.minecraft.nbt.TagParser.parseTag(request.get("stack").getAsString())).orElseThrow();
            if (!player.isCreative() || !BuiltInRegistries.ITEM.getKey(stack.getItem()).toString().equals("create:schematic"))
                throw new IllegalArgumentException("A creative lab player and a deployed Create schematic are required");
            var packet = Class.forName("com.simibubi.create.content.schematics.packet.SchematicPlacePacket");
            packet.getMethod("handle", ServerPlayer.class).invoke(packet.getConstructor(ItemStack.class).newInstance(stack), player);
        } else if (action.equals("bearing_assemble") || action.equals("bearing_disassemble")) {
            var p = request.getAsJsonArray("position");
            var be = LabSession.server.overworld().getBlockEntity(new BlockPos(p.get(0).getAsInt(), p.get(1).getAsInt(), p.get(2).getAsInt()));
            if (be == null || !be.getClass().getName().equals("com.simibubi.create.content.contraptions.bearing.MechanicalBearingBlockEntity"))
                throw new IllegalArgumentException("Expected a native Create mechanical bearing");
            be.getClass().getMethod(action.equals("bearing_assemble") ? "assemble" : "disassemble").invoke(be);
        } else if (action.equals("physics_toggle")) {
            var p = request.getAsJsonArray("position");
            var be = LabSession.server.overworld().getBlockEntity(new BlockPos(p.get(0).getAsInt(), p.get(1).getAsInt(), p.get(2).getAsInt()));
            if (be == null || !be.getClass().getName().equals("dev.simulated_team.simulated.content.blocks.physics_assembler.PhysicsAssemblerBlockEntity"))
                throw new IllegalArgumentException("Expected a native Simulated physics assembler");
            be.getClass().getMethod("assembleOrDisassemble").invoke(be);
        } else throw new IllegalArgumentException("Unknown native Create test action");
        var result = new JsonObject(); result.addProperty("action", action); return result;
    }
}
