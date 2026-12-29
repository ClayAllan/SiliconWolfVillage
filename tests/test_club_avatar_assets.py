"""The public presets have fixed IDs and a shared thumbnail download budget."""
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from service.club_profiles import AVATARS
from ui.club_avatars import CATALOG, thumbnail


class AvatarAssets(unittest.TestCase):
    def test_repertoire_sizes_and_atlas_slots(self):
        root = ROOT / "ui/assets/avatars"
        self.assertEqual(tuple(CATALOG), AVATARS)
        self.assertEqual(len(set(CATALOG.values())), 36)
        self.assertEqual(len(list(root.rglob("*.webp"))), 75)
        self.assertLessEqual(sum(p.stat().st_size for p in root.glob("*.webp")), 300 * 1024)
        for avatar in AVATARS:
            with self.subTest(avatar=avatar):
                group, num = avatar.split("_")
                y, x = divmod(int(num) - 1, 4)
                with Image.open(root / (group + "_v1.webp")) as sheet:
                    self.assertEqual(sheet.size, (512, 384))
                    tile = sheet.crop((x * 128, y * 128, (x + 1) * 128, (y + 1) * 128)).convert("RGB")
                for folder, size in [("small", 128), ("large", 256)]:
                    with Image.open(root / folder / (avatar + ".webp")) as image:
                        self.assertEqual(image.size, (size, size))
                        self.assertEqual(image.format, "WEBP")
                        diff = ImageChops.difference(tile, image.convert("RGB").resize(tile.size))
                        self.assertLess(max(ImageStat.Stat(diff).mean), 12)

    def test_neutral_is_static_and_outside_the_palette(self):
        from base64 import b64decode
        from ui.club_avatars import avatar_html
        self.assertNotIn("neutral", CATALOG)
        image = thumbnail("neutral")
        self.assertTrue(image.startswith("data:image/svg+xml;base64,"))
        self.assertEqual(b64decode(image.split(",")[1]), (ROOT / "ui/assets/club_neutral.svg").read_bytes())
        from unittest.mock import patch
        with patch("ui.club_avatars._url", return_value="./media/neutral.svg"):
            self.assertIn("./media/neutral.svg", avatar_html("neutral"))
        self.assertIn('aria-label="默认头像"', avatar_html("neutral"))

    def test_unknown_ids_never_resolve_to_files(self):
        for value in (None, {}, "../forest_01", "forest_13", "FANTASY_01", "traveler_1"):
            self.assertEqual(thumbnail(value), "")

    def verify_wheel(self):
        wheel, = (ROOT / "dist").glob("*.whl")
        with ZipFile(wheel) as bundle:
            files = list((ROOT / "ui/assets/avatars").rglob("*.webp"))
            files.extend([ROOT / "ui/club_profile_widgets" / ("avatar." + suffix) for suffix in ("css", "js")])
            files.append(ROOT / "ui/club_table_widgets/avatars.js")
            files.append(ROOT / "ui/assets/club_neutral.svg")
            files.append(ROOT / "ui/club_profile_widgets/portrait.js")
            for source in files:
                self.assertEqual(bundle.read(source.relative_to(ROOT).as_posix()), source.read_bytes())


if __name__ == "__main__":
    if sys.argv[1:] == ["--wheel"]:
        AvatarAssets().verify_wheel()
        print("PASS packaged club portrait assets and widgets")
    unittest.main(argv=[sys.argv[0]])
