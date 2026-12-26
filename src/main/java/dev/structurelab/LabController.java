package dev.structurelab;

import com.google.gson.*;
import net.neoforged.bus.api.SubscribeEvent;
import net.neoforged.fml.common.EventBusSubscriber;
import net.neoforged.neoforge.event.tick.ServerTickEvent;
import java.util.*;

/**
 * Hold inputs on EvansComputerMod's Wireless Xbox Controller for the hidden client's player. The mod's client reads
 * the physical keyboard, which a hidden window must not touch, so this sends what that client would send, every
 * tick, into the mod's own packet handler: the paired item, the radio link and the receiver module are all real.
 * No compile-time dependency on ECM.
 */
@EventBusSubscriber(modid = "structurelab")
public final class LabController {
    private static final String PACKAGE = "com.example.evanscomputermod.controller.";
    private static volatile Set<String> held;   // null: not connected
    private static volatile String error;

    /** {inputs: ["ls_up", "a", ...]} connects (or changes what is held); {connected: false} lets go. */
    public static JsonObject set(JsonObject request) throws Exception {
        LabSession.requireLab(); LabPlayer.requireHidden();
        boolean connected = !request.has("connected") || request.get("connected").getAsBoolean();
        error = null;
        if (connected) {
            Set<String> next = new TreeSet<>();
            if (request.has("inputs")) for (JsonElement e : request.getAsJsonArray("inputs")) {
                if (Class.forName(PACKAGE + "ControllerInput").getMethod("byId", String.class).invoke(null, e.getAsString()) == null)
                    throw new IllegalArgumentException("Unknown controller input " + e.getAsString());
                next.add(e.getAsString());
            }
            if (controllerId() == null) throw new IllegalStateException("Hold a controller paired with a computer first");
            held = next;
            send(true, next);
        } else {
            held = null;
            send(false, Set.of());
        }
        JsonObject out = new JsonObject(); out.addProperty("connected", connected);
        out.add("held", LabBridge.GSON.toJsonTree(connected ? held : Set.of())); return out;
    }

    /** What the player's own client says: connected by a right-click, and as which player (0: the computer has not answered). */
    public static JsonObject clientState() throws Exception {
        LabSession.requireLab();
        return net.minecraft.client.Minecraft.getInstance().submit(() -> {
            JsonObject out = new JsonObject();
            try {
                Class<?> client = Class.forName(PACKAGE + "client.ControllerClient");
                out.addProperty("active", (Boolean) client.getMethod("isWorldActive").invoke(null));
                out.addProperty("player", (Integer) client.getMethod("player").invoke(null));
                out.addProperty("message", (String) client.getMethod("statusMessage").invoke(null));
            } catch (ReflectiveOperationException e) { out.addProperty("error", LabBridge.message(e)); }
            return out;
        }).get(10, java.util.concurrent.TimeUnit.SECONDS);
    }

    private static Object controllerId() throws Exception {
        var stack = LabPlayer.serverPlayer().getMainHandItem();
        return Class.forName(PACKAGE + "ControllerData").getMethod("id", net.minecraft.world.item.ItemStack.class).invoke(null, stack);
    }

    private static void send(boolean connected, Set<String> inputs) throws Exception {
        Object id = controllerId();
        if (id == null) return;
        Class<?> input = Class.forName(PACKAGE + "ControllerInput"), state = Class.forName(PACKAGE + "ControllerState"), packet = Class.forName(PACKAGE + "ControllerPackets$Input");
        Set<Object> pressed = new HashSet<>();
        for (String name : inputs) pressed.add(input.getMethod("byId", String.class).invoke(null, name));
        Object message = packet.getConstructor(UUID.class, boolean.class, state).newInstance(id, connected, state.getMethod("of", Set.class).invoke(null, pressed));
        Class.forName(PACKAGE + "ControllerServer").getMethod("deliverInput", net.minecraft.server.level.ServerPlayer.class, packet).invoke(null, LabPlayer.serverPlayer(), message);
    }

    @SubscribeEvent public static void tick(ServerTickEvent.Post event) {
        Set<String> now = held;
        if (now == null || LabSession.server == null || LabSession.server.getPlayerList().getPlayers().isEmpty()) return;
        try { send(true, now); }
        catch (Exception e) { if (error == null) { error = LabBridge.message(e); org.slf4j.LoggerFactory.getLogger("structurelab").error("Controller input failed", e); } held = null; }
    }
}
