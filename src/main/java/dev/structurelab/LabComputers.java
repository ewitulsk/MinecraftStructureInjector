package dev.structurelab;
import com.google.gson.*;
import net.minecraft.core.BlockPos;
/** Optional computer diagnostics; no dependency on ECM, and only available in a lab world. */
public final class LabComputers {
    public static JsonObject inspect(JsonObject request) throws Exception {
        LabSession.requireLab();
        JsonObject out = new JsonObject();
        boolean absolute = request.has("absolute") && request.get("absolute").getAsBoolean();
        for (JsonElement position : request.getAsJsonArray("positions")) {
            JsonArray array = position.getAsJsonArray();
            BlockPos pos = new BlockPos(array.get(0).getAsInt(), array.get(1).getAsInt(), array.get(2).getAsInt());
            if (!absolute) pos = pos.offset(LabSession.ORIGIN);
            var be = LabSession.server.overworld().getBlockEntity(pos);
            if (be != null && be.getClass().getName().equals("com.example.evanscomputermod.speaker.SpeakerBlockEntity")) {
                Object audio = be.getClass().getMethod("audio").invoke(be);
                JsonObject speaker = new JsonObject();
                speaker.addProperty("samples_played", ((Number) audio.getClass().getMethod("samplesDrained").invoke(audio)).longValue());
                out.add(array.toString(), speaker);
                continue;
            }
            if (be == null || !be.getClass().getName().equals("com.example.evanscomputermod.block.TerminalBlockEntity")) continue;
            JsonObject status = new JsonObject();
            status.addProperty("id", be.getClass().getMethod("getComputerId").invoke(be).toString());
            // Only builds with portable disk images report an image error.
            try { status.addProperty("error", be.getClass().getMethod("getImageError").invoke(be).toString()); }
            catch (NoSuchMethodException ignored) { status.addProperty("error", ""); }
            var hub = be.getClass().getMethod("getPeripheralHub").invoke(be);
            status.add("peripherals", LabBridge.GSON.toJsonTree(hub.getClass().getMethod("names").invoke(hub)));
            var computer = be.getClass().getMethod("getComputer").invoke(be);
            status.addProperty("instance", computer == null ? 0 : System.identityHashCode(computer));
            status.addProperty("worker_alive", computer != null && workerAlive(computer, status.get("id").getAsString()));
            var registry = Class.forName("com.example.evanscomputermod.computer.ComputerRegistry");
            status.addProperty("active_count", (Integer) registry.getMethod("getActiveCount").invoke(null));
            out.add(array.toString(), status);
        }
        return out;
    }
    /** ECM removed isWorkerAlive(); newer builds name the worker thread after the computer. */
    private static boolean workerAlive(Object computer, String id) throws Exception {
        try { return (Boolean) computer.getClass().getMethod("isWorkerAlive").invoke(computer); }
        catch (NoSuchMethodException ignored) {
            String name = "WASM-Worker-" + id.substring(0, 8);
            return Thread.getAllStackTraces().keySet().stream().anyMatch(t -> t.isAlive() && t.getName().startsWith(name));
        }
    }
}
