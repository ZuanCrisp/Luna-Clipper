# Copyright (C) 2026 Miqdad
# SPDX-License-Identifier: AGPL-3.0-or-later
#
# This file is part of Luna. See LICENSE and NOTICE at the repository root.

"""Tests for Luna v3.4.0 subtitle presets, planner, legacy aliases, and FFmpeg graphs."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from luna import ffmpeg_setup, studio_service, subtitle_styles

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

PUNCT_WORDS = [
    {"start": 0.2, "end": 0.55, "text": "Ketika"},
    {"start": 0.55, "end": 0.72, "text": "lu"},
    {"start": 0.72, "end": 0.90, "text": "gak"},
    {"start": 0.90, "end": 1.30, "text": "ngerti"},
    {"start": 1.30, "end": 1.65, "text": "game"},
    {"start": 1.65, "end": 1.85, "text": "dari"},
    {"start": 1.85, "end": 2.20, "text": "uang"},
    {"start": 2.20, "end": 2.55, "text": "ini,"},
    {"start": 2.75, "end": 3.05, "text": "bayangin"},
    {"start": 3.05, "end": 3.30, "text": "selama"},
    {"start": 3.30, "end": 3.65, "text": "40"},
    {"start": 3.65, "end": 4.10, "text": "tahun."},
]
PUNCT_CUES = [
    {"start": 0.2, "end": 2.55, "text": "Ketika lu gak ngerti game dari uang ini,"},
    {"start": 2.75, "end": 4.10, "text": "bayangin selama 40 tahun."},
]

NOPUNCT_WORDS = [
    {"start": 0.0, "end": 0.399, "text": "lu"},
    {"start": 0.399, "end": 0.839, "text": "ketakutan"},
    {"start": 0.839, "end": 1.199, "text": "bahkan"},
    {"start": 1.199, "end": 1.48, "text": "apa"},
    {"start": 1.48, "end": 1.639, "text": "kata"},
    {"start": 1.639, "end": 1.76, "text": "orang"},
    {"start": 1.76, "end": 1.959, "text": "nih"},
    {"start": 1.959, "end": 2.36, "text": "pecunal"},
    {"start": 2.36, "end": 2.68, "text": "nih"},
    {"start": 2.68, "end": 3.199, "text": "banyak"},
    {"start": 3.199, "end": 3.399, "text": "banyak"},
    {"start": 3.399, "end": 3.639, "text": "Ca"},
    {"start": 3.639, "end": 3.8, "text": "tanya"},
    {"start": 3.8, "end": 3.959, "text": "gua"},
    {"start": 3.959, "end": 4.24, "text": "gimana"},
    {"start": 4.24, "end": 4.519, "text": "kok"},
    {"start": 4.519, "end": 4.68, "text": "kalau"},
    {"start": 4.68, "end": 5.079, "text": "misalnya"},
    {"start": 5.079, "end": 5.279, "text": "orang"},
    {"start": 5.279, "end": 5.44, "text": "tua"},
    {"start": 5.44, "end": 5.6, "text": "gua"},
    {"start": 5.6, "end": 5.88, "text": "enggak"},
    {"start": 5.88, "end": 6.16, "text": "support"},
]
NOPUNCT_CUES = [
    {"start": 0.0, "end": 1.959, "text": "lu ketakutan bahkan apa kata orang nih"},
    {"start": 1.959, "end": 3.959, "text": "pecunal nih banyak banyak Ca tanya gua"},
    {"start": 3.959, "end": 6.16, "text": "gimana kok kalau misalnya orang tua gua enggak support"},
]


def _make_sample_mp4(path: str, width: int = 360, height: int = 640, duration: float = 3.0) -> None:
    cmd = [
        "ffmpeg", "-y", "-v", "error",
        "-f", "lavfi", "-i", f"color=c=0x28323c:s={width}x{height}:r=24:d={duration:.2f}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={duration:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-shortest", path,
    ]
    subprocess.run(cmd, check=True)


class TestSubtitleStylesV340(unittest.TestCase):
    def test_aliases_and_unknown_resolution(self):
        self.assertEqual(subtitle_styles.resolve_sub_style("none"), "none")
        self.assertEqual(subtitle_styles.resolve_sub_style("luna-karaoke"), "spotlight")
        self.assertEqual(subtitle_styles.resolve_sub_style("luna-clean"), "stacked")
        self.assertEqual(subtitle_styles.resolve_sub_style("luna-focus"), "headline")
        self.assertEqual(subtitle_styles.resolve_sub_style("marker"), "marker")
        self.assertEqual(subtitle_styles.resolve_sub_style("does-not-exist"), "none")
        self.assertEqual(subtitle_styles.resolve_sub_style("does-not-exist", default="selene"), "selene")

    def test_all_presets_generate_valid_ass_for_punct_and_nopunct_words(self):
        expected = ("selene", "spotlight", "stacked", "punch", "emerald", "editorial", "headline", "invert", "marker")
        self.assertEqual(tuple(subtitle_styles.STUDIO_SUB_PRESETS.keys()), expected)
        for label, cues, words, end_t in (
            ("punct", PUNCT_CUES, PUNCT_WORDS, 4.5),
            ("nopunct", NOPUNCT_CUES, NOPUNCT_WORDS, 6.2),
        ):
            for style in expected:
                with self.subTest(dataset=label, style=style):
                    ass_txt = studio_service._build_studio_ass(
                        cues, 0.0, end_t, 1080, 1920, 1.0, 50.0,
                        subtitle_styles.STUDIO_SUB_PRESETS[style]["default_y"],
                        style, words=words,
                    )
                    self.assertIn("[Events]", ass_txt)
                    self.assertIn("Dialogue:", ass_txt)

    def test_invert_diff_spans_are_non_overlapping_and_build_complex_graph(self):
        plan = subtitle_styles.plan_preset_timeline("invert", NOPUNCT_WORDS, 6.5)
        self.assertTrue(plan["top_heroes"])
        spans = [(h["hero_t0"], h["end"]) for h in plan["top_heroes"]]
        spans += [(d["t0"], d["t1"]) for d in plan["lower_diffs"]]
        spans.sort()
        for (_, e0), (s1, _) in zip(spans, spans[1:]):
            self.assertLessEqual(e0, s1 + 1e-6)

        bundle = subtitle_styles.build_subtitle_filter_bundle(
            NOPUNCT_CUES, 0.0, 6.2, 1080, 1920, 1.0, 50.0, 64.8, "invert",
            words=NOPUNCT_WORDS,
            selene_builder=studio_service._build_selene_ass,
            resolve_words_fn=studio_service._cue_resolved_words,
        )
        try:
            self.assertTrue(bundle.needs_complex_graph)
            chain = bundle.build_complex_video_chain("[0:v:0]", "[vout]", ["setpts=PTS-STARTPTS"])
            self.assertIn("lutrgb=r=0:g=0:b=0", chain)
            self.assertIn("blend=all_mode=difference", chain)
            self.assertIn("maskedmerge", chain)
        finally:
            bundle.cleanup()
        self.assertEqual(bundle.temp_files, [])

    def test_studio_js_preset_ids_and_default_y_match_backend(self):
        js_path = os.path.join(ROOT, "luna", "assets", "ui", "studio.js")
        with open(js_path, encoding="utf-8") as fh:
            js = fh.read()
        m = re.search(r"const SUBTITLE_PRESETS = \[(.*?)\];", js, re.DOTALL)
        self.assertIsNotNone(m)
        js_presets = {}
        for item in re.finditer(r"id:\s*'([^']+)'(?:[^}]*defaultY:\s*([0-9.]+))?", m.group(1)):
            if item.group(1) != "none":
                js_presets[item.group(1)] = float(item.group(2))
        py_presets = {k: float(v["default_y"]) for k, v in subtitle_styles.STUDIO_SUB_PRESETS.items()}
        self.assertEqual(list(js_presets.keys()), list(py_presets.keys()))
        for k in py_presets:
            self.assertAlmostEqual(js_presets[k], py_presets[k], places=1)

    def test_invert_preview_frame_and_export_with_and_without_music(self):
        if not ffmpeg_setup.ensure_ffmpeg():
            self.skipTest("FFmpeg required")
        with tempfile.TemporaryDirectory() as tmp:
            clip_path = os.path.join(tmp, "clip.mp4")
            music_path = os.path.join(tmp, "studio_assets", "bgm.wav")
            os.makedirs(os.path.dirname(music_path), exist_ok=True)
            _make_sample_mp4(clip_path, width=360, height=640, duration=3.0)
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=220:duration=3.0", music_path],
                check=True,
            )
            proj = {"id": "p_inv", "action": "type_yt_ai_clip", "files": [{"id": "c1", "file_path": clip_path}]}
            fake_resolved = (proj, tmp, proj["files"][0], clip_path, None)
            with (
                patch.object(studio_service, "_resolve_project_clip", return_value=fake_resolved),
                patch.object(studio_service, "get_studio_music_path", return_value=music_path),
            ):
                jpg, err = studio_service.render_studio_preview_frame(
                    "p_inv", "c1",
                    {"timestamp": 0.6, "start": 0.0, "end": 3.0, "subStyle": "invert", "cues": NOPUNCT_CUES[:2], "words": NOPUNCT_WORDS[:14]},
                )
                self.assertIsNone(err)
                self.assertTrue(jpg and jpg.startswith(b"\xff\xd8"))

                out_no_bgm, _, err1 = studio_service.export_studio_clip(
                    "p_inv", "c1",
                    {"start": 0.0, "end": 3.0, "subStyle": "invert", "cues": NOPUNCT_CUES[:2], "words": NOPUNCT_WORDS[:14]},
                )
                self.assertIsNone(err1)
                self.assertTrue(out_no_bgm and os.path.getsize(out_no_bgm) > 1000)

                out_bgm, _, err2 = studio_service.export_studio_clip(
                    "p_inv", "c1",
                    {
                        "start": 0.0, "end": 3.0, "subStyle": "invert",
                        "cues": NOPUNCT_CUES[:2], "words": NOPUNCT_WORDS[:14],
                        "music": {"assetName": "bgm.wav", "volume": 30, "sliceStart": 0.0},
                    },
                )
                self.assertIsNone(err2)
                self.assertTrue(out_bgm and os.path.getsize(out_bgm) > 1000)

                fps_out = subprocess.check_output(
                    ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "default=nw=1:nk=1", out_bgm],
                    text=True,
                ).strip()
                self.assertEqual(fps_out, "60/1")

    def test_selene_clean_no_outline_and_single_event_per_half_cue(self):
        ass_txt = studio_service._build_selene_ass(PUNCT_CUES, 0.0, 4.5, 1080, 1920, 1.0, 50.0, 78.0)
        style_line = next(ln for ln in ass_txt.splitlines() if ln.startswith("Style: Selene,"))
        cols = style_line.split(",")
        self.assertEqual(cols[16], "0")  # Outline=0
        self.assertIn(r"\bord0", ass_txt)
        dlgs = [ln for ln in ass_txt.splitlines() if ln.startswith("Dialogue:")]
        self.assertGreaterEqual(len(dlgs), 2)
        for a, b in zip(dlgs, dlgs[1:]):
            a_end = a.split(",", 3)[2]
            b_start = b.split(",", 3)[1]
            self.assertLessEqual(a_end, b_start)

    def test_animated_bundle_fps60_and_planner_rules(self):
        for style in ("spotlight", "stacked", "punch", "emerald", "editorial", "headline", "invert", "marker"):
            bundle = subtitle_styles.build_subtitle_filter_bundle(
                NOPUNCT_CUES, 0.0, 6.2, 1080, 1920, 1.0, 50.0,
                subtitle_styles.STUDIO_SUB_PRESETS[style]["default_y"],
                style, words=NOPUNCT_WORDS,
                selene_builder=studio_service._build_selene_ass,
                resolve_words_fn=studio_service._cue_resolved_words,
            )
            try:
                self.assertEqual(bundle.target_fps, 60)
                if not bundle.needs_complex_graph:
                    self.assertIn("fps=60", bundle.vf_filters)
            finally:
                bundle.cleanup()

        sel_bundle = subtitle_styles.build_subtitle_filter_bundle(
            PUNCT_CUES, 0.0, 4.5, 1080, 1920, 1.0, 50.0, 78.0, "selene",
            selene_builder=studio_service._build_selene_ass,
        )
        try:
            self.assertIsNone(sel_bundle.target_fps)
            self.assertNotIn("fps=60", sel_bundle.vf_filters)
        finally:
            sel_bundle.cleanup()

        chk_bundle = subtitle_styles.build_subtitle_filter_bundle(
            NOPUNCT_CUES, 0.0, 6.2, 1080, 1920, 1.0, 50.0, 64.8, "invert",
            words=NOPUNCT_WORDS,
            selene_builder=studio_service._build_selene_ass,
            resolve_words_fn=studio_service._cue_resolved_words,
            pts_offset=1.0,
        )
        try:
            self.assertIsNone(chk_bundle.target_fps)
        finally:
            chk_bundle.cleanup()

        # Emerald: never 2 hero cues back-to-back & strict chronological order
        em_plan = subtitle_styles.plan_preset_timeline("emerald", NOPUNCT_WORDS, 6.5)
        prev_hero = False
        for g in em_plan["groups"]:
            is_hero = g["kind"] != "normal"
            self.assertFalse(prev_hero and is_hero, f"Consecutive emerald heroes: {em_plan['groups']}")
            if g["kind"] == "hero_top" and g["words"]:
                self.assertLessEqual(g["hero_t"], min(w["start"] for w in g["words"]))
            if g["kind"] == "hero_bottom" and g["words"]:
                self.assertGreaterEqual(g["hero_t"], max(w["start"] for w in g["words"]))
            prev_hero = is_hero

        # Editorial: balanced 1-3 words max on L1 and L3
        ed_plan = subtitle_styles.plan_preset_timeline("editorial", NOPUNCT_WORDS, 6.5)
        for g in ed_plan["groups"]:
            self.assertLessEqual(len(g["l1"]), 3)
            self.assertLessEqual(len(g["l3"]), 3)

        # Stacked: strictly 1-2 lines max for both punctuated and unpunctuated words
        for sample_words, sample_span in ((PUNCT_WORDS, 4.5), (NOPUNCT_WORDS, 6.5)):
            st_plan = subtitle_styles.plan_preset_timeline("stacked", sample_words, sample_span)
            self.assertTrue(st_plan["groups"])
            for g in st_plan["groups"]:
                self.assertGreaterEqual(len(g["lines"]), 1)
                self.assertLessEqual(len(g["lines"]), 2, f"Stacked exceeded 2 lines: {g['lines']}")

    def test_editorial_and_headline_heroes_appear_in_place(self):
        for style in ("editorial", "headline"):
            with self.subTest(style=style):
                ass_txt = studio_service._build_studio_ass(
                    NOPUNCT_CUES, 0.0, 6.2, 1080, 1920, 1.0, 50.0,
                    subtitle_styles.STUDIO_SUB_PRESETS[style]["default_y"],
                    style, words=NOPUNCT_WORDS,
                )
                self.assertNotIn(r"\move(", ass_txt)
                self.assertNotIn(r"\clip(", ass_txt)
                hero_lines = [ln for ln in ass_txt.splitlines() if ln.startswith("Dialogue:") and ",Hero," in ln]
                self.assertTrue(hero_lines)
                for ln in hero_lines:
                    self.assertIn(r"\pos(", ln)


if __name__ == "__main__":
    unittest.main()
