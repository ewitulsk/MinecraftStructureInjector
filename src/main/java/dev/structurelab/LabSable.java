package dev.structurelab;

import com.google.gson.*;
import java.lang.reflect.Method;

/**
 * Sable sub-levels (physics bodies) through the Sable companion API, reached reflectively so the lab still loads
 * without Sable. A sub-level's blocks live in a far-away plot; its pose maps plot space into the world.
 */
public final class LabSable {
    static Object call(Object target, String name, Object... args) throws Exception {
        for (Method m : target.getClass().getMethods())
            if (m.getName().equals(name) && m.getParameterCount() == args.length) { m.setAccessible(true); return m.invoke(target, args); }
        throw new NoSuchMethodException(target.getClass().getName() + "." + name);
    }
    static double num(Object vector, String axis) throws Exception { return ((Number) call(vector, axis)).doubleValue(); }

    public static JsonObject list(JsonObject request) throws Exception {
        LabSession.requireLab();
        Class<?> companion;
        try { companion = Class.forName("dev.ryanhcode.sable.companion.SableCompanion"); }
        catch (ClassNotFoundException e) { throw new IllegalStateException("Sable is not loaded in this lab (launch with --mods modded)"); }
        Object instance = companion.getField("INSTANCE").get(null);
        Class<?> box = Class.forName("dev.ryanhcode.sable.companion.math.BoundingBox3d");
        double r = request.has("radius") ? request.get("radius").getAsDouble() : 4096;
        var o = LabSession.ORIGIN;
        Object bounds = box.getConstructor(double.class, double.class, double.class, double.class, double.class, double.class)
            .newInstance(o.getX() - r, o.getY() - r, o.getZ() - r, o.getX() + r, o.getY() + r, o.getZ() + r);
        Method all = companion.getMethod("getAllIntersecting", net.minecraft.world.level.Level.class, Class.forName("dev.ryanhcode.sable.companion.math.BoundingBox3dc"));
        JsonArray list = new JsonArray();
        for (Object sub : (Iterable<?>) all.invoke(instance, LabSession.server.overworld(), bounds)) {
            JsonObject j = new JsonObject();
            j.addProperty("uuid", call(sub, "getUniqueId").toString());
            Object name = call(sub, "getName"); if (name != null) j.addProperty("name", name.toString());
            Object pose = call(sub, "logicalPose"), p = call(pose, "position"), q = call(pose, "orientation");
            j.add("pos", LabBridge.GSON.toJsonTree(new double[]{num(p, "x") - o.getX(), num(p, "y") - o.getY(), num(p, "z") - o.getZ()}));
            double qx = num(q, "x"), qy = num(q, "y"), qz = num(q, "z"), qw = num(q, "w");
            j.add("orientation", LabBridge.GSON.toJsonTree(new double[]{qx, qy, qz, qw}));
            Object rp = call(pose, "rotationPoint");
            j.add("rotation_point", LabBridge.GSON.toJsonTree(new double[]{num(rp, "x"), num(rp, "y"), num(rp, "z")}));
            // Heading of the sub-level's local +X axis, in degrees about world +Y (0 = still facing +X).
            double fx = 1 - 2 * (qy * qy + qz * qz), fz = 2 * (qx * qz - qw * qy);
            j.addProperty("heading", Math.toDegrees(Math.atan2(-fz, fx)));
            j.addProperty("tilt", Math.toDegrees(Math.acos(Math.max(-1, Math.min(1, 1 - 2 * (qx * qx + qz * qz))))));
            try {
                Object plotBox = call(call(sub, "getPlot"), "getBoundingBox");
                j.add("plot_min", LabBridge.GSON.toJsonTree(new int[]{(int) call(plotBox, "minX"), (int) call(plotBox, "minY"), (int) call(plotBox, "minZ")}));
                j.add("plot_max", LabBridge.GSON.toJsonTree(new int[]{(int) call(plotBox, "maxX"), (int) call(plotBox, "maxY"), (int) call(plotBox, "maxZ")}));
            } catch (Exception ignored) {}
            list.add(j);
        }
        JsonObject out = new JsonObject(); out.add("sublevels", list); out.addProperty("count", list.size());
        return out;
    }
}
