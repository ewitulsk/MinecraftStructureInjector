import base64
import io
import zipfile
import unittest
from unittest.mock import patch
from structurelab.builder import Structure
from structurelab.computer import disk_image, terminal, redstone_link_interface


class ComputerTests(unittest.TestCase):
    def test_binary_nested_files(self):
        image = disk_image({"etc/controller.py": "print('go')", "binary": bytes([0, 255, 7])})
        with zipfile.ZipFile(io.BytesIO(base64.b64decode(image))) as z:
            self.assertEqual(z.read("etc/controller.py"), b"print('go')")
            self.assertEqual(z.read("binary"), bytes([0, 255, 7]))

    def test_deterministic_image(self):
        self.assertEqual(disk_image({"b": "2", "a": "1"}), disk_image({"a": "1", "b": "2"}))

    def test_paths_are_validated(self):
        for path in ("/root", "../escape", "a/../b", "C:/file", "a\\b", "a./file"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                disk_image({path: "bad"})

    def test_size_bound(self):
        with self.assertRaises(ValueError):
            disk_image({"large": bytes(8 * 1024 * 1024 + 1)})

    def test_case_aliased_implicit_directories_are_rejected(self):
        with self.assertRaises(ValueError):
            disk_image({"Route/one": "a", "route/two": "b"})

    def test_off_and_idle_intent(self):
        s = Structure((3, 2, 2))
        terminal(s, (0, 0, 0), {"state": "saved"}, powered=False)
        tag = s.blocks[(0, 0, 0)][2]
        self.assertEqual(int(tag["wasRunning"]), 0)
        self.assertEqual(str(tag["startupCommand"]), "")
        self.assertNotIn("computerId", tag)
        self.assertNotIn("imageBinding", tag)
        self.assertEqual(tag["diskImage"].tag_id, 7)
        redstone_link_interface(s, (1, 0, 0))
        self.assertEqual(str(s.blocks[(1, 0, 0)][2]["id"]), "evanscomputermod:redstone_link_interface")

    def test_startup_requires_single_bounded_command(self):
        s = Structure((1, 1, 1))
        for startup in ("a\nb", "a\rb", "a" * 4097):
            with self.assertRaises(ValueError):
                terminal(s, (0, 0, 0), {}, startup=startup)

    def test_assembly_identifies_autonomous_body_before_unfreezing(self):
        from structurelab import vehicle
        frozen = {"value": False}
        def tick(op, **kwargs):
            frozen["value"] = kwargs["action"] == "freeze"
            return {}
        def bodies():
            # An autonomous body has already left the old helper's search area once unfrozen.
            return [{"uuid": "rover", "pos": [4, 2, 2] if frozen["value"] else [40, 2, 2],
                     "plot_min": [101, 129, 200]}]
        with patch.object(vehicle, "clear_bodies"), patch.object(vehicle, "submit"), \
                patch.object(vehicle, "rpc", side_effect=tick), patch.object(vehicle, "bodies", side_effect=bodies), \
                patch.object(vehicle, "command", return_value=["Assembled"]), patch.object(vehicle.time, "sleep"):
            body = vehicle.assemble("rover.nbt", (9, 5, 5), structure_min=(1, 1, 0))
        self.assertEqual(body.uuid, "rover")
        self.assertEqual(body.origin, (100, 128, 200))


if __name__ == "__main__":
    unittest.main()
