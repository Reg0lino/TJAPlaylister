from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parent.parent


class TestCategoryDisplay(unittest.TestCase):
    def test_category_role_is_exposed_to_qml(self):
        app = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")
        self.assertIn("CategoryRole = TitleRole + 17", app)
        self.assertIn('self.CategoryRole: b"category"', app)
        self.assertIn('self.CategoryRole: "category"', app)

    def test_song_cards_use_the_fixed_category_color_palette(self):
        qml = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        for token in (
            "categoryDisplayName", "categoryFillColor", "categoryBorderColor",
            "categoryOutlineColor", "categoryChipFlow", "Text.Outline",
            '"#AAE3EB"', '"#FFCDEB"', '"#E8E9F1"', '"#FFE38C"',
            '"#99E6A7"', '"#E7E38C"', '"#FFBF9E"',
        ):
            with self.subTest(token=token):
                self.assertIn(token, qml)
        self.assertIn('return name === "Children & Folk" ? "Kids/Folk" : name', qml)
        self.assertIn('text: categoryChip.displayCategory', qml)

    def test_song_cards_show_useful_metadata_in_compact_horizontal_rows(self):
        qml = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        song_card = qml[qml.index("id: songList"):qml.index("visible: songList.count === 0")]
        for field in (
            "model.title", "model.subtitle", "model.category", "model.categories",
            "model.genre", "model.levels", "model.eseCategories", "model.songFolders",
        ):
            with self.subTest(field=field):
                self.assertIn(field, song_card)
        self.assertIn('text: "FOLDER  "', song_card)
        self.assertIn('text: "ESE CATEGORY  "', song_card)
        self.assertIn('text: "DIFFICULTY  "', song_card)
        self.assertIn('text: "GENRE  "', song_card)

    def test_song_cards_do_not_show_unwanted_metadata_or_ready_badges(self):
        qml = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        song_card = qml[qml.index("id: songList"):qml.index("visible: songList.count === 0")]
        for unwanted in (
            "LAST MODIFIED", "ESE PLATFORM(S)", "ESE VERSION(S)",
            '"READY"', '"NO HASH"', "LOCAL CATEGORIES",
        ):
            with self.subTest(unwanted=unwanted):
                self.assertNotIn(unwanted, song_card)

    def test_full_metadata_roles_are_exposed_to_qml(self):
        app = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")
        for role in (
            'self.EsePlatformsRole: b"esePlatforms"',
            'self.EseVersionsRole: b"eseVersions"',
            'self.EseCategoriesRole: b"eseCategories"',
            'self.LevelsRole: b"levels"',
            'self.SongFolderRole: b"songFolder"',
            'self.SongFoldersRole: b"songFolders"',
            'self.CategoriesRole: b"categories"',
        ):
            with self.subTest(role=role):
                self.assertIn(role, app)

    def test_folder_open_controls_precede_play_controls(self):
        qml = (ROOT / "qml" / "Main.qml").read_text(encoding="utf-8")
        app = (ROOT / "tja_playlister_app.py").read_text(encoding="utf-8")
        self.assertIn('text: "📂"', qml)
        self.assertIn("bridge.openSongFolder(model.identity)", qml)
        self.assertIn("bridge.openPlaylistSongFolder(index)", qml)
        self.assertIn("def openSongFolder(", app)
        self.assertIn("def openPlaylistSongFolder(", app)
        self.assertIn("def _open_chart_folder(", app)
        song_card = qml[qml.index("id: songList"):qml.index("visible: songList.count === 0")]
        self.assertLess(song_card.index('text: "📂"'), song_card.index('text: "▶"'))


if __name__ == "__main__":
    unittest.main(verbosity=2)
