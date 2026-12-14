import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tja_playlister_integrity import (
    FileFingerprint,
    analyze_hash_collisions,
    atomic_write_many,
    build_playlist_box_def,
    build_playlist_payload,
    build_root_box_def,
    build_song_list_text,
    clean_yataidon_subtitle,
    dedupe_song_entries,
    enrich_catalog_with_ese,
    iter_tja_catalog_paths,
    load_ese_memberships,
    load_playlists_from_songs,
    parse_ese_song_list_text,
    playlist_root_for_songs,
    fingerprint_file,
    is_valid_combined_hash,
    is_valid_difficulty_hash,
    parse_box_def_text,
    parse_tja_metadata,
    parse_yataidon_song_list_text,
    plan_incremental_refresh,
    resolve_cached_path,
    validate_playlist_name,
    write_playlist_for_songs,
    write_playlist_for_test,
)


def song(hash_char="a", title="Test Song", subtitle="Artist", length=32):
    return {"hash": hash_char * length, "title": title, "subtitle": subtitle}


class TestHashRules(unittest.TestCase):
    def test_accepts_one_to_five_md5_difficulty_hashes(self):
        for length in (32, 64, 96, 128, 160):
            with self.subTest(length=length):
                self.assertTrue(is_valid_combined_hash("a" * length))

    def test_rejects_sentinel_empty_non_hex_and_wrong_lengths(self):
        for value in ("", "0", "g" * 32, "a" * 31, "a" * 192):
            with self.subTest(value=value):
                self.assertFalse(is_valid_combined_hash(value))

    def test_individual_difficulty_hash_must_be_one_md5(self):
        self.assertTrue(is_valid_difficulty_hash("a" * 32))
        self.assertFalse(is_valid_difficulty_hash("a" * 64))
        self.assertFalse(is_valid_difficulty_hash("z" * 32))

    def test_combines_hashes_in_difficulty_order(self):
        from tja_playlister_integrity import combine_difficulty_hashes
        self.assertEqual(combine_difficulty_hashes(["a" * 32, "", None, "b" * 32]), "a" * 32 + "b" * 32)


class TestTjaMetadata(unittest.TestCase):
    def test_parses_localized_fields_comment_and_courses_before_start(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "song.tja"
            path.write_text(
                "TITLE:Default\nTITLEEN:English Title\nSUBTITLE:--Default Artist\n"
                "SUBTITLEEN:++English Artist\nCOMMENT:Extra note\nGENRE:Rock\n"
                "COURSE:Oni\nLEVEL:9\n#START\n1111,\nTITLE:Should not be read\n",
                encoding="utf-8",
            )
            meta = parse_tja_metadata(path)
        self.assertEqual(meta["title"], "English Title")
        self.assertEqual(meta["subtitle"], "English Artist")
        self.assertEqual(meta["comment_field"], "Extra note")
        self.assertEqual(meta["artist_candidate"], "English Artist")
        self.assertEqual(meta["genre"], "Rock")
        self.assertEqual(meta["courses"], [{"course": "Oni", "level": "9"}])
        self.assertNotIn("Should not be read", str(meta))

    def test_subtitle_prefixes_match_yataidon(self):
        self.assertEqual(clean_yataidon_subtitle("--Artist"), "Artist")
        self.assertEqual(clean_yataidon_subtitle("++Artist"), "Artist")
        self.assertEqual(clean_yataidon_subtitle("/ Artist"), "Artist")
        self.assertEqual(clean_yataidon_subtitle("Artist"), "Artist")

    def test_reads_cp932_and_utf8_bom(self):
        with tempfile.TemporaryDirectory() as temp:
            cp_path = Path(temp) / "cp.tja"
            cp_path.write_bytes("TITLE:テスト曲\n#START\n".encode("cp932"))
            bom_path = Path(temp) / "bom.tja"
            bom_path.write_bytes(b"\xef\xbb\xbf" + "TITLE:日本語\n#START\n".encode("utf-8"))
            self.assertEqual(parse_tja_metadata(cp_path)["title"], "テスト曲")
            self.assertEqual(parse_tja_metadata(bom_path)["title"], "日本語")

    def test_inline_comments_are_preserved_as_candidates_not_assumed_artist(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "comment.tja"
            path.write_text("TITLE:Song // Composer Name\n#START\n", encoding="utf-8")
            result = parse_tja_metadata(path)
        self.assertEqual(result["inline_comments"], ["Composer Name"])
        self.assertEqual(result["artist_candidate"], "Composer Name")


class TestCachePaths(unittest.TestCase):
    def test_resolves_install_relative_songs_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install = root / "YataiDON"
            songs = install / "Songs"
            target = songs / "Pack" / "Song" / "song.tja"
            target.parent.mkdir(parents=True)
            target.write_text("TITLE:Song\n#START\n", encoding="utf-8")
            result = resolve_cached_path(r"Songs\Pack\Song\song.tja", install, songs)
        self.assertEqual(result, target.resolve())

    def test_resolves_songs_relative_path(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install = root / "YataiDON"
            songs = install / "Songs"
            target = songs / "Pack" / "song.tja"
            target.parent.mkdir(parents=True)
            target.write_text("x", encoding="utf-8")
            result = resolve_cached_path(r"Pack\song.tja", install, songs)
        self.assertEqual(result, target.resolve())

    def test_rejects_path_traversal_outside_songs_root(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install = root / "YataiDON"
            songs = install / "Songs"
            songs.mkdir(parents=True)
            outside = install / "secrets.tja"
            outside.write_text("x", encoding="utf-8")
            result = resolve_cached_path(r"..\secrets.tja", install, songs)
        self.assertIsNone(result)


class TestIncrementalRefresh(unittest.TestCase):
    def test_classifies_added_changed_unchanged_and_removed_files(self):
        old = {
            "same": FileFingerprint(10, 100),
            "changed": FileFingerprint(10, 100),
            "removed": FileFingerprint(1, 1),
        }
        current = {
            "same": FileFingerprint(10, 100),
            "changed": FileFingerprint(11, 100),
            "added": FileFingerprint(2, 2),
        }
        plan = plan_incremental_refresh(old, current)
        self.assertEqual(plan, {
            "added": ["added"],
            "changed": ["changed"],
            "unchanged": ["same"],
            "removed": ["removed"],
        })

    def test_mtime_change_alone_invalidates_metadata_cache(self):
        plan = plan_incremental_refresh(
            {"song": FileFingerprint(100, 1000)},
            {"song": FileFingerprint(100, 1001)},
        )
        self.assertEqual(plan["changed"], ["song"])
        self.assertEqual(plan["unchanged"], [])

    def test_fingerprint_captures_size_and_nanosecond_mtime(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "song.tja"
            path.write_bytes(b"12345")
            result = fingerprint_file(path)
        self.assertEqual(result.size, 5)
        self.assertGreater(result.mtime_ns, 0)

    def test_cache_uses_our_own_file_fingerprint_not_yataidon_mtime(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "song.tja"
            path.write_bytes(b"first")
            before = fingerprint_file(path)
            path.write_bytes(b"second")
            after = fingerprint_file(path)
            disk_stat = path.stat()

        # The size change deterministically invalidates the fingerprint. The
        # filesystem may retain the same mtime for two rapid writes, so do not
        # require the clock value itself to advance in this test. Confirm that
        # the value we store comes directly from our own filesystem stat.
        self.assertNotEqual(before.size, after.size)
        self.assertEqual(after.size, disk_stat.st_size)
        self.assertEqual(after.mtime_ns, disk_stat.st_mtime_ns)

    def test_mtime_ns_is_a_local_cache_field(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "song.tja"
            path.write_bytes(b"same-size")
            before = fingerprint_file(path)
            import os
            os.utime(path, ns=(path.stat().st_atime_ns, before.mtime_ns + 2_000_000_000))
            after = fingerprint_file(path)
        self.assertEqual(before.size, after.size)
        self.assertNotEqual(before.mtime_ns, after.mtime_ns)


class TestHashCollisionSafety(unittest.TestCase):
    def test_same_hash_different_title_artist_is_disambiguable(self):
        records = [
            {**song(title="Song A", subtitle="Artist A"), "path": "a.tja"},
            {**song(title="Song B", subtitle="Artist B"), "path": "b.tja"},
        ]
        result = analyze_hash_collisions(records)
        self.assertEqual(result["collision_groups"], 1)
        self.assertEqual(result["disambiguable_groups"], 1)
        self.assertEqual(result["ambiguous_groups"], 0)

    def test_same_hash_and_exact_metadata_is_ambiguous(self):
        records = [
            {**song(), "path": "a.tja"},
            {**song(), "path": "b.tja"},
        ]
        result = analyze_hash_collisions(records)
        self.assertEqual(result["ambiguous_groups"], 1)
        self.assertFalse(result["examples"][0]["safe_by_exact_title_subtitle"])

    def test_empty_hashes_are_not_collision_groups(self):
        result = analyze_hash_collisions([{"hash": "", "path": "a.tja"}, {"hash": "", "path": "b.tja"}])
        self.assertEqual(result["collision_groups"], 0)

    def test_dedupes_same_yataidon_entry_but_preserves_different_title_same_hash(self):
        entries = [song(), song(), song(title="Alternate Title")]
        result = dedupe_song_entries(entries)
        self.assertEqual(len(result), 2)
        self.assertEqual(result[1]["title"], "Alternate Title")


class TestYataidonPlaylistFormat(unittest.TestCase):
    def test_blank_subtitle_retains_required_third_field(self):
        text = build_song_list_text([song(subtitle="")])
        self.assertTrue(text.endswith("|\n"))
        self.assertEqual(parse_yataidon_song_list_text(text), [song(subtitle="")])

    def test_round_trip_preserves_order_and_unicode(self):
        entries = [song(title="太鼓の達人 – Song"), song(hash_char="b", title="Second", subtitle="Artist")]
        text = build_song_list_text(entries)
        parsed = parse_yataidon_song_list_text(text)
        self.assertEqual(parsed, entries)

    def test_parser_ignores_bad_rows_and_uses_first_three_fields_like_yataidon(self):
        text = "too|few\n" + ("a" * 32) + "|Song|Artist|extra\n"
        self.assertEqual(parse_yataidon_song_list_text(text), [{"hash": "a" * 32, "title": "Song", "subtitle": "Artist"}])

    def test_parser_strips_utf8_bom_from_hash(self):
        text = "\ufeff" + ("a" * 32) + "|Song|Artist\n"
        self.assertEqual(parse_yataidon_song_list_text(text)[0]["hash"], "a" * 32)

    def test_rejects_pipe_or_newline_in_title_and_subtitle(self):
        for bad in (song(title="Bad|Title"), song(title="Bad\nTitle"), song(subtitle="Bad|Artist"), song(subtitle="Bad\rArtist")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                build_song_list_text([bad])

    def test_rejects_missing_or_sentinel_hash(self):
        with self.assertRaises(ValueError):
            build_song_list_text([{"hash": "0", "title": "Song", "subtitle": ""}])
        with self.assertRaises(ValueError):
            build_song_list_text([{"hash": "", "title": "Song", "subtitle": ""}])

    def test_playlist_name_rejects_path_traversal_and_windows_reserved_names(self):
        for name in ("", ".", "..", "../oops", "bad/name", "bad:name", "CON", "LPT1.txt", "trailing."):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_playlist_name(name)

    def test_playlist_name_allows_unicode_and_spaces(self):
        self.assertEqual(validate_playlist_name("太鼓 Playlist 2026"), "太鼓 Playlist 2026")

    def test_box_def_contains_title_color_and_optional_explanation(self):
        parsed = parse_box_def_text(build_playlist_box_def("Punk Selection", "A playlist description."))
        self.assertEqual(parsed["TITLE"], "Punk Selection")
        self.assertEqual(parsed["BOXCOLOR"], "#F79242")
        self.assertEqual(parsed["BOXEXPLANATION1"], "A playlist description.")
        self.assertNotIn("COLLECTION", parsed)

    def test_box_def_rejects_multiline_description_injection(self):
        with self.assertRaises(ValueError):
            build_playlist_box_def("Test", "Safe\n#COLLECTION:FAVORITE")

    def test_root_box_definition_is_minimal_and_standard(self):
        self.assertEqual(build_root_box_def(), "#TITLE:TJAPlaylister\n#BOXCOLOR:#F79242\n")

    def test_atomic_playlist_write_creates_expected_folder_layout(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "TJAPlaylister"
            folder = write_playlist_for_test(root, "Punk Selection", "Description", [song()])
            self.assertEqual((root / "box.def").read_text(encoding="utf-8"), build_root_box_def())
            self.assertEqual(parse_box_def_text((folder / "box.def").read_text(encoding="utf-8"))["TITLE"], "Punk Selection")
            self.assertEqual(parse_yataidon_song_list_text((folder / "song_list.txt").read_text(encoding="utf-8")), [song()])

    def test_existing_root_box_def_is_preserved(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "TJAPlaylister"
            root.mkdir()
            (root / "box.def").write_text("#TITLE:My Existing Folder\n", encoding="utf-8")
            write_playlist_for_test(root, "Test", "", [song()])
            self.assertEqual((root / "box.def").read_text(encoding="utf-8"), "#TITLE:My Existing Folder\n")

    def test_second_save_replaces_managed_files_but_preserves_other_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "TJAPlaylister"
            folder = write_playlist_for_test(root, "Test", "Old description", [song()])
            note = folder / "notes.txt"
            note.write_text("user note", encoding="utf-8")
            second = song(hash_char="b", title="Second Song")
            write_playlist_for_test(root, "Test", "New description", [second])
            box = parse_box_def_text((folder / "box.def").read_text(encoding="utf-8"))
            rows = parse_yataidon_song_list_text((folder / "song_list.txt").read_text(encoding="utf-8"))
            self.assertEqual(box["BOXEXPLANATION1"], "New description")
            self.assertEqual(rows, [second])
            self.assertEqual(note.read_text(encoding="utf-8"), "user note")

    def test_atomic_write_rolls_back_first_file_if_second_replace_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a = root / "box.def"
            b = root / "song_list.txt"
            a.write_bytes(b"old box")
            b.write_bytes(b"old list")
            real_replace = __import__("os").replace
            call_count = {"value": 0}

            def fail_second(src, dst):
                call_count["value"] += 1
                if call_count["value"] == 2:
                    raise PermissionError("simulated sharing violation")
                return real_replace(src, dst)

            with mock.patch("tja_playlister_integrity.os.replace", side_effect=fail_second):
                with self.assertRaises(OSError):
                    atomic_write_many({a: b"new box", b: b"new list"})
            self.assertEqual(a.read_bytes(), b"old box")
            self.assertEqual(b.read_bytes(), b"old list")

    def test_staging_failure_does_not_modify_existing_playlist(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            target = root / "song_list.txt"
            target.write_bytes(b"old list")
            # A destination whose parent is an existing regular file causes staging failure.
            blocker = root / "not-a-directory"
            blocker.write_text("blocker", encoding="utf-8")
            with self.assertRaises(OSError):
                atomic_write_many({target: b"new list", blocker / "box.def": b"bad"})
            self.assertEqual(target.read_bytes(), b"old list")


class TestFullAuditIntegration(unittest.TestCase):
    def test_audit_scans_external_songs_excludes_app_and_ese_folders_and_writes_compact_report(self):
        import contextlib
        import io
        import json
        import sqlite3
        import sys
        from tja_playlister_integrity_audit import main as audit_main

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            install = root / "YataiDON"
            songs = install / "Songs"
            ese = songs / "ESE-Version-Sorting"
            tja = songs / "Outside ESE" / "Test Song" / "song.tja"
            tja.parent.mkdir(parents=True)
            tja.write_text("TITLE:Test Song\nSUBTITLE:--Test Artist\nGENRE:Rock\n#START\n", encoding="utf-8")

            # A .tja file inside auxiliary app output must not become a library song.
            private_playlist_tja = songs / "TJAPlaylister" / "Playlist A" / "should_not_scan.tja"
            private_playlist_tja.parent.mkdir(parents=True)
            private_playlist_tja.write_text("TITLE:Not a library song\n#START\n", encoding="utf-8")

            ese_list = ese / "Arcade" / "Game" / "09 Pop" / "song_list.txt"
            ese_list.parent.mkdir(parents=True)
            chart_hash = "a" * 32
            ese_list.write_text(f"{chart_hash}|Test Song|Test Artist\n", encoding="utf-8")

            stat = tja.stat()
            db_path = install / "scores.db"
            install.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(db_path)
            connection.execute(
                "CREATE TABLE song_cache (path TEXT, version INTEGER, mtime INTEGER, size INTEGER, "
                "hash_0 TEXT, hash_1 TEXT, hash_2 TEXT, hash_3 TEXT, hash_4 TEXT, "
                "title TEXT, subtitle TEXT, levels TEXT)"
            )
            connection.execute(
                "INSERT INTO song_cache VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (r"Songs\Outside ESE\Test Song\song.tja", 4, 123456789, stat.st_size,
                 chart_hash, "", "", "", "", "Test Song", "Test Artist", "-1,-1,-1,-1,-1"),
            )
            connection.commit()
            connection.close()

            report_path = root / "compact.json"
            argv = [
                "tja_playlister_integrity_audit.py",
                "--songs-root", str(songs),
                "--ese-root", str(ese),
                "--yataidon-root", str(install),
                "--db", str(db_path),
                "--report", str(report_path),
            ]
            with mock.patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(audit_main(), 0)
            console = output.getvalue()
            report = json.loads(report_path.read_text(encoding="utf-8"))
            report_size = report_path.stat().st_size

        self.assertEqual(report["full_library"]["tja_files"], 1)
        self.assertEqual(report["full_library"]["exact_path_matches"], 1)
        self.assertEqual(report["full_library"]["cache_size_mismatches"], 0)
        self.assertEqual(report["ese_reference"]["exact_hash_matches"], 1)
        self.assertIn("mtime comparison", console)
        self.assertLess(report_size, 5_000)


class TestESEBootstrap(unittest.TestCase):
    def test_parses_arcade_and_console_path_memberships(self):
        chart_hash = "a" * 32
        arcade = parse_ese_song_list_text(
            f"{chart_hash}|Song|Artist\n",
            "Arcade/04 AC4/09 Namco Original/song_list.txt",
        )[0]
        console = parse_ese_song_list_text(
            f"{chart_hash}|Song|Artist\n",
            "Console/Wii/01 Pop/song_list.txt",
        )[0]
        self.assertEqual((arcade["platform"], arcade["version"], arcade["category"]),
                         ("Arcade", "04 AC4", "09 Namco Original"))
        self.assertEqual((console["platform"], console["version"], console["category"]),
                         ("Console", "Wii", "01 Pop"))

    def test_parser_accepts_bom_and_ignores_bad_or_sentinel_rows(self):
        chart_hash = "b" * 64
        text = (
            "\ufeff" + chart_hash + "|Song|Artist\n"
            + "0|No Hash|\n"
            + "bad|Malformed\n"
            + "g" * 32 + "|Invalid Hex|Artist\n"
        )
        rows = parse_ese_song_list_text(text, "Arcade/Version/Genre/song_list.txt")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["hash"], chart_hash)

    def test_duplicate_rows_within_one_list_collapse(self):
        chart_hash = "c" * 32
        text = f"{chart_hash}|Song|Artist\n{chart_hash}|Song|Artist\n"
        rows = parse_ese_song_list_text(text, "Arcade/Game/Genre/song_list.txt")
        self.assertEqual(len(rows), 1)

    def test_loader_preserves_membership_across_multiple_lists(self):
        chart_hash = "d" * 32
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            a = root / "Arcade" / "Game A" / "09 Pop" / "song_list.txt"
            b = root / "Console" / "Console B" / "01 Pop" / "song_list.txt"
            a.parent.mkdir(parents=True)
            b.parent.mkdir(parents=True)
            a.write_bytes(("\ufeff" + f"{chart_hash}|Song|Artist\n").encode("utf-8"))
            b.write_text(f"{chart_hash}|Song|Artist\n", encoding="utf-8")
            rows = load_ese_memberships(root)
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["platform"] for row in rows}, {"Arcade", "Console"})

    def test_loader_reads_cp932_ese_song_lists(self):
        chart_hash = "9" * 32
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            list_path = root / "Console" / "Classic" / "02 Anime" / "song_list.txt"
            list_path.parent.mkdir(parents=True)
            list_path.write_bytes(f"{chart_hash}|太鼓の達人|日本語アーティスト\n".encode("cp932"))
            rows = load_ese_memberships(root)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "太鼓の達人")

    def test_enrichment_preserves_external_songs_without_ese_membership(self):
        inside = song(title="ESE Song", subtitle="Artist")
        outside = song(hash_char="b", title="Local Custom Song", subtitle="Local Artist")
        memberships = parse_ese_song_list_text(
            f"{inside['hash']}|ESE Song|Artist\n", "Arcade/Version/Genre/song_list.txt"
        )
        enriched = enrich_catalog_with_ese([inside, outside], memberships)
        self.assertEqual(len(enriched), 2)
        self.assertTrue(enriched[0]["in_ese"])
        self.assertFalse(enriched[1]["in_ese"])
        self.assertEqual(enriched[1]["ese_memberships"], [])

    def test_unique_hash_can_match_even_when_metadata_changed(self):
        local = song(title="Current Song Title", subtitle="Current Artist")
        older_ese_metadata = parse_ese_song_list_text(
            f"{local['hash']}|Older Song Title|Older Artist\n", "Arcade/Version/Genre/song_list.txt"
        )
        enriched = enrich_catalog_with_ese([local], older_ese_metadata)
        self.assertTrue(enriched[0]["in_ese"])
        self.assertEqual(enriched[0]["ese_memberships"][0]["match_type"], "unique_hash")

    def test_hash_collision_requires_matching_metadata_to_disambiguate(self):
        first = song(hash_char="f", title="First Song", subtitle="First Artist")
        second = song(hash_char="f", title="Second Song", subtitle="Second Artist")
        non_matching_ese = parse_ese_song_list_text(
            f"{first['hash']}|Old Title|Old Artist\n", "Arcade/Version/Genre/song_list.txt"
        )
        enriched = enrich_catalog_with_ese([first, second], non_matching_ese)
        self.assertFalse(enriched[0]["in_ese"])
        self.assertFalse(enriched[1]["in_ese"])

    def test_hash_collision_can_be_disambiguated_by_exact_metadata(self):
        first = song(hash_char="f", title="First Song", subtitle="First Artist")
        second = song(hash_char="f", title="Second Song", subtitle="Second Artist")
        matching_ese = parse_ese_song_list_text(
            f"{second['hash']}|Second Song|Second Artist\n", "Arcade/Version/Genre/song_list.txt"
        )
        enriched = enrich_catalog_with_ese([first, second], matching_ese)
        self.assertFalse(enriched[0]["in_ese"])
        self.assertTrue(enriched[1]["in_ese"])
        self.assertEqual(enriched[1]["ese_memberships"][0]["match_type"], "exact_metadata")

    def test_same_title_with_different_chart_hashes_is_not_cross_matched(self):
        first = song(hash_char="a", title="Same Title", subtitle="Same Artist")
        second = song(hash_char="b", title="Same Title", subtitle="Same Artist")
        membership = parse_ese_song_list_text(
            f"{first['hash']}|Same Title|Same Artist\n", "Arcade/Version/Genre/song_list.txt"
        )
        enriched = enrich_catalog_with_ese([first, second], membership)
        self.assertTrue(enriched[0]["in_ese"])
        self.assertFalse(enriched[1]["in_ese"])

    def test_a_song_can_keep_more_than_one_ese_membership(self):
        chart_hash = "e" * 32
        catalog = [song(hash_char="e", title="Shared Song", subtitle="Artist")]
        rows = (
            parse_ese_song_list_text(f"{chart_hash}|Shared Song|Artist\n", "Arcade/AC4/09 Pop/song_list.txt")
            + parse_ese_song_list_text(f"{chart_hash}|Shared Song|Artist\n", "Arcade/AC5/09 Pop/song_list.txt")
        )
        enriched = enrich_catalog_with_ese(catalog, rows)
        self.assertEqual(len(enriched[0]["ese_memberships"]), 2)


class TestCatalogBoundaryAndOutputRoot(unittest.TestCase):
    def test_catalog_scans_all_external_songs_but_skips_auxiliary_folders(self):
        with tempfile.TemporaryDirectory() as temp:
            songs = Path(temp) / "Songs"
            paths = [
                songs / "OfficialDB" / "song1.tja",
                songs / "Custom Charts" / "song2.tja",
                songs / "Personal" / "song3.tja",
                songs / "OfficialDB" / "Playlists" / "legit_nested_song.tja",
                songs / "ESE-Version-Sorting" / "not-a-song.tja",
                songs / "TJAPlaylister" / "Playlist" / "not-a-song.tja",
                songs / "Playlists" / "Legacy" / "not-a-song.tja",
            ]
            for path in paths:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("TITLE:Test\n#START\n", encoding="utf-8")
            found = iter_tja_catalog_paths(songs)
        self.assertEqual({p.name for p in found}, {"song1.tja", "song2.tja", "song3.tja", "legit_nested_song.tja"})

    def test_playlist_root_is_exactly_songs_tjaplaylister(self):
        songs = Path("/test/YataiDON/Songs")
        self.assertEqual(playlist_root_for_songs(songs), songs / "TJAPlaylister")

    def test_realistic_write_layout_uses_app_folder_then_playlist_subfolder(self):
        with tempfile.TemporaryDirectory() as temp:
            songs = Path(temp) / "YataiDON" / "Songs"
            songs.mkdir(parents=True)
            original = songs / "Outside ESE" / "original.tja"
            original.parent.mkdir(parents=True)
            original.write_text("TITLE:Original\n#START\n1111,\n", encoding="utf-8")
            original_bytes = original.read_bytes()
            folder = write_playlist_for_songs(songs, "Punk Set", "", [song()])
            expected_root = songs / "TJAPlaylister"
            self.assertEqual(folder, expected_root / "Punk Set")
            self.assertTrue((expected_root / "box.def").is_file())
            self.assertTrue((folder / "box.def").is_file())
            self.assertTrue((folder / "song_list.txt").is_file())
            self.assertFalse((songs / "Playlists").exists())
            self.assertEqual(original.read_bytes(), original_bytes)
            self.assertEqual(list(expected_root.rglob("*.tja")), [])

    def test_saved_playlists_reload_from_disk_with_order_and_description(self):
        with tempfile.TemporaryDirectory() as temp:
            songs = Path(temp) / "Songs"
            first = song(title="First", subtitle="Artist 1")
            second = song(hash_char="b", title="Second", subtitle="Artist 2")
            write_playlist_for_songs(songs, "Reordered Set", "Saved description", [second, first])
            # Reload through a fresh call, as a newly launched app would.
            loaded = load_playlists_from_songs(songs)
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0]["name"], "Reordered Set")
        self.assertEqual(loaded[0]["description"], "Saved description")
        self.assertEqual(loaded[0]["entries"], [second, first])

    def test_playlist_loader_ignores_incomplete_non_playlist_folders(self):
        with tempfile.TemporaryDirectory() as temp:
            songs = Path(temp) / "Songs"
            write_playlist_for_songs(songs, "Complete", "", [song()])
            incomplete = songs / "TJAPlaylister" / "Not a playlist"
            incomplete.mkdir(parents=True)
            (incomplete / "notes.txt").write_text("not a playlist", encoding="utf-8")
            loaded = load_playlists_from_songs(songs)
        self.assertEqual([item["folder"] for item in loaded], ["Complete"])

    def test_same_song_can_be_in_multiple_playlists_but_not_twice_in_one(self):
        with tempfile.TemporaryDirectory() as temp:
            songs = Path(temp) / "Songs"
            one = write_playlist_for_songs(songs, "First", "", [song(), song()])
            two = write_playlist_for_songs(songs, "Second", "", [song()])
            self.assertEqual(len(parse_yataidon_song_list_text((one / "song_list.txt").read_text())), 1)
            self.assertEqual(len(parse_yataidon_song_list_text((two / "song_list.txt").read_text())), 1)



if __name__ == "__main__":
    unittest.main(verbosity=2)
