import os
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from luna.clipper import clipper, config, downloader, highlights, local_scorer, pipeline
from luna.clipper.text_boundaries import (
    snap_clip_bounds_to_words,
    snap_highlights_to_words,
    word_safe_pause_window,
)


def _make_tone_wav(path: str, duration_s: float = 120.0) -> None:
    """Create a synthetic mono wav: quiet baseline with a loud 2.5kHz excitement burst at [70s, 88s]."""
    expr = (
        "0.04*sin(2*PI*300*t)*(1-between(t,70,88))"
        "+0.75*(sin(2*PI*300*t)+sin(2*PI*2800*t))*between(t,70,88)"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=8000:d={duration_s:.1f}",
            path,
        ],
        check=True,
        timeout=30,
    )


class TestWordBoundaryPolish(unittest.TestCase):
    def test_snap_clip_bounds_resolves_mid_word_start_and_end_and_drops_orphan_tail(self):
        words = [
            {"start": 0.00, "end": 0.60, "text": "Sebelumnya"},
            {"start": 0.62, "end": 1.10, "text": "gua"},
            {"start": 1.12, "end": 1.60, "text": "ngomong"},
            {"start": 1.62, "end": 2.10, "text": "harusnya."},
            {"start": 2.50, "end": 3.00, "text": "Sekarang"},
            {"start": 3.02, "end": 3.60, "text": "kita"},
            {"start": 3.65, "end": 4.20, "text": "bahas"},
            {"start": 4.22, "end": 4.80, "text": "intinya."},
            {"start": 5.30, "end": 5.90, "text": "Lanjut"},
            {"start": 5.92, "end": 6.40, "text": "cerita."},
        ]
        # Start cuts inside orphan sentence-ending word "harusnya." -> advances to "Sekarang" with safe lead-in inside [2.10, 2.50]
        # End cuts early inside "Lanjut" (5.40 < 45% of 0.60s) -> snaps back to end of "intinya." + tail_out inside [4.80, 5.30]
        ns, ne = snap_clip_bounds_to_words(1.75, 5.40, words, duration=10.0, lead_in=0.12, tail_out=0.25)
        self.assertGreaterEqual(ns, 2.10)
        self.assertLessEqual(ns, 2.50)
        self.assertGreaterEqual(ne, 4.80)
        self.assertLessEqual(ne, 5.30)

        # Start cuts early inside "Sekarang" (2.60 < 45% of 0.50s) -> snaps back to "Sekarang" start minus safe lead-in
        ns2, ne2 = snap_clip_bounds_to_words(2.60, 4.65, words, duration=10.0, lead_in=0.12, tail_out=0.25)
        self.assertGreaterEqual(ns2, 2.10)
        self.assertLessEqual(ns2, 2.50)
        # End covers >45% of "intinya." -> includes full word + tail air
        self.assertGreaterEqual(ne2, 4.80)
        self.assertLessEqual(ne2, 5.30)

    def test_snap_clip_bounds_preserves_peak_and_duration_invariants(self):
        words = [
            {"start": float(i), "end": float(i) + 0.8, "text": f"kata{i}"}
            for i in range(30)
        ]
        # Peak sits near original start/end: snapping must never push peak_time outside [new_s, new_e]
        ns, ne = snap_clip_bounds_to_words(
            1.6, 22.2, words, duration=30.0, min_clip_s=20.0, max_clip_s=22.0, peak_time=1.65
        )
        self.assertLessEqual(ns, 1.65)
        self.assertGreaterEqual(ne, 1.65)
        self.assertGreaterEqual(ne - ns, 18.0)
        self.assertLessEqual(ne - ns, 22.0)

    def test_snap_highlights_enforces_zero_overlap_and_compilation_segments(self):
        words = [
            {"start": float(i) * 0.5, "end": float(i) * 0.5 + 0.4, "text": f"w{i}"}
            for i in range(120)
        ]
        hls = [
            {"start_time": 0.2, "end_time": 20.3, "peak_time": 10.0},
            {"start_time": 20.2, "end_time": 42.3, "peak_time": 30.0},
        ]
        snapped = snap_highlights_to_words(hls, words, duration=60.0)
        self.assertEqual(len(snapped), 2)
        self.assertLessEqual(snapped[0]["end_time"], snapped[1]["start_time"])
        self.assertLessEqual(snapped[0]["start_time"], snapped[0]["peak_time"])
        self.assertLessEqual(snapped[0]["peak_time"], snapped[0]["end_time"])

        comp = [
            {
                "start_time": 1.2,
                "end_time": 30.2,
                "is_compilation": True,
                "segments": [
                    {"start": 1.2, "end": 8.3, "note": "a"},
                    {"start": 20.2, "end": 30.2, "note": "b"},
                ],
            }
        ]
        snapped_comp = snap_highlights_to_words(comp, words, duration=60.0)
        self.assertEqual(snapped_comp[0]["start_time"], snapped_comp[0]["segments"][0]["start"])
        self.assertEqual(snapped_comp[0]["end_time"], snapped_comp[0]["segments"][-1]["end"])

    def test_word_safe_pause_window_and_audio_pause_clamping(self):
        words = [
            {"start": 1.0, "end": 1.8, "text": "prev"},
            {"start": 2.2, "end": 2.8, "text": "open"},
            {"start": 3.0, "end": 5.6, "text": "close"},
            {"start": 6.0, "end": 6.5, "text": "next"},
        ]
        min_s, max_s, min_e, max_e = word_safe_pause_window(2.15, 5.75, words, offset=0.0)
        self.assertAlmostEqual(min_s, 1.8)
        self.assertAlmostEqual(max_s, 2.2)
        self.assertAlmostEqual(min_e, 5.6)
        self.assertAlmostEqual(max_e, 6.0)

        with patch.object(clipper, "_probe_has_audio", return_value=True), \
             patch.object(clipper, "_find_quiet_audio_valley", return_value=None) as mock_valley:
            rs, re_t = clipper._snap_bounds_to_audio_pause(
                "dummy.mp4", 2.15, 5.75,
                min_start=min_s, max_start=max_s, min_end=min_e, max_end=max_e,
            )
            self.assertEqual((rs, re_t), (2.15, 5.75))
            calls = mock_valley.call_args_list
            self.assertEqual(len(calls), 2)
            self.assertGreaterEqual(calls[0].args[1], 1.8)
            self.assertLessEqual(calls[0].args[2], 2.2)
            self.assertGreaterEqual(calls[1].args[1], 5.6)
            self.assertLessEqual(calls[1].args[2], 6.0)

        # Fallback +0.20 tail pad in crop_highlights_local must respect max_end
        with tempfile.TemporaryDirectory() as tmp:
            src = os.path.join(tmp, "src.mp4")
            with open(src, "wb") as f:
                f.write(b"0")
            captured = {}

            def fake_crop(clip_src, rel_s, rel_e, *args, **kwargs):
                captured["rel_s"] = rel_s
                captured["rel_e"] = rel_e
                return args[1]

            with patch.object(clipper, "_probe_dims", return_value=(640, 360, 30.0)), \
                 patch.object(clipper, "_get_encoder_flags", return_value=["-c:v", "libx264"]), \
                 patch.object(clipper, "_snap_bounds_to_audio_pause", return_value=(2.15, 5.92)), \
                 patch.object(clipper, "crop_clip_local", side_effect=fake_crop):
                res = clipper.crop_highlights_local(
                    src,
                    [{"start_time": 2.15, "end_time": 5.92, "title": "T"}],
                    out_dir=tmp,
                    sidecar_words=words,
                )
            self.assertEqual(res[0]["end_time"], 6.0)
            self.assertEqual(captured["rel_e"], 6.0)

    def test_snap_clip_bounds_preserves_silent_lead_in_and_outro_and_accepts_word_key(self):
        words = [
            {"start": 100.0, "end": 102.0, "word": "Gila"},
            {"start": 102.2, "end": 105.0, "word": "banget"},
            {"start": 105.2, "end": 108.0, "word": "serius"},
            {"start": 115.0, "end": 120.0, "word": "mantap."},
        ]
        # Wide silent lead-in (20s) and silent outro (10s) must stay untouched (mediashare/gameplay buildup).
        self.assertEqual(
            snap_clip_bounds_to_words(80.0, 130.0, words, duration=200.0, min_clip_s=0.0, max_clip_s=0.0),
            (80.0, 130.0),
        )
        # Mid-word cut with "word" key still snaps cleanly to word edge with safe breathing air.
        ns, ne = snap_clip_bounds_to_words(100.4, 118.0, words, duration=200.0, lead_in=0.12, tail_out=0.25)
        self.assertAlmostEqual(ns, 99.88)
        self.assertAlmostEqual(ne, 120.25)
        # word_safe_pause_window clamps max_end >= min_end even with overlapping word times.
        ov_words = [
            {"start": 1.0, "end": 2.0, "text": "open"},
            {"start": 1.8, "end": 3.0, "text": "close"},
            {"start": 2.9, "end": 3.5, "text": "overlap"},
        ]
        _mins, _maxs, min_e, max_e = word_safe_pause_window(1.0, 2.85, ov_words)
        assert min_e is not None and max_e is not None
        self.assertGreaterEqual(max_e, min_e)


class TestLocalScorerNeighborClamping(unittest.TestCase):
    def test_append_candidate_and_signal_anchor_clamp_to_neighbor_segments(self):
        # Adjacent non-overlapping segments separated by 0.05s gaps must never bleed into neighbors
        segs = [
            {"start": 0.0, "end": 5.0, "text": "Kalimat awal sekali selesai."},
            {"start": 5.05, "end": 16.0, "text": "Anjir gila parah kaget banget di sini!"},
            {"start": 16.05, "end": 27.0, "text": "Ternyata ini inti cerita yang paling lucu!"},
            {"start": 27.05, "end": 35.0, "text": "Kalimat berikutnya yang sudah topik lain."},
        ]
        picks = local_scorer.score_segments_locally(
            segs, duration=40.0, num_clips=1, min_clip_s=20.0, max_clip_s=30.0
        )
        self.assertEqual(len(picks), 1)
        # Candidate starting at seg[1] (5.05) must not go below seg[0].end (5.0)
        # Candidate ending at seg[2] (27.0) must not go above seg[3].start (27.05)
        if picks[0]["start_time"] >= 4.9:
            self.assertGreaterEqual(picks[0]["start_time"], 5.0)
        if picks[0]["end_time"] <= 27.2:
            self.assertLessEqual(picks[0]["end_time"], 27.05)

        heatmap = [{"start": 14.0, "end": 18.0, "value": 0.95}]
        anchors = local_scorer.build_signal_anchor_candidates(
            segs, 40.0, [], heatmap=heatmap, min_clip_s=20.0, max_clip_s=30.0, limit=1
        )
        if anchors:
            if anchors[0]["start_time"] >= 4.9:
                self.assertGreaterEqual(anchors[0]["start_time"], 5.0)
            if anchors[0]["end_time"] <= 27.2:
                self.assertLessEqual(anchors[0]["end_time"], 27.05)


class TestResolveAudioStreamSource(unittest.TestCase):
    def test_local_file_and_socks_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "local.mp4")
            with open(p, "wb") as f:
                f.write(b"data")
            self.assertEqual(downloader.resolve_audio_stream_source(p), (os.path.realpath(p), {}))

        with patch.object(downloader, "is_socks_proxy", return_value=True), \
             patch.object(downloader, "_import_ytdlp") as mock_imp:
            self.assertIsNone(downloader.resolve_audio_stream_source("https://www.youtube.com/watch?v=abc12345678"))
            mock_imp.assert_not_called()

    def test_low_bitrate_selector_403_fallback_and_active_livestream_reraise(self):
        seen_formats = []

        class _MockYdl:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def extract_info(self, url, download=False):
                seen_formats.append(self.opts["format"])
                if len(seen_formats) == 1:
                    raise RuntimeError("HTTP Error 403: Forbidden")
                return {
                    "url": "https://cdn.example/audio.m4a",
                    "http_headers": {"User-Agent": "LunaTest"},
                }

        with patch.object(downloader, "is_socks_proxy", return_value=False), \
             patch.object(downloader, "create_youtube_dl", side_effect=lambda opts, **_k: _MockYdl(opts)):
            res = downloader.resolve_audio_stream_source("https://www.youtube.com/watch?v=abc12345678", low_bitrate=True)

        self.assertEqual(res, ("https://cdn.example/audio.m4a", {"User-Agent": "LunaTest"}))
        self.assertEqual(
            seen_formats,
            ["bestaudio[abr<=70]/worstaudio/bestaudio", "bestaudio[ext=m4a]/bestaudio/best"],
        )

        class _LiveYdl(_MockYdl):
            def extract_info(self, url, download=False):
                return {"is_live": True, "live_status": "is_live"}

        with patch.object(downloader, "is_socks_proxy", return_value=False), \
             patch.object(downloader, "create_youtube_dl", side_effect=lambda opts, **_k: _LiveYdl(opts)):
            with self.assertRaises(downloader.ActiveLivestreamError):
                downloader.resolve_audio_stream_source("https://www.youtube.com/watch?v=abc12345678")


class TestRangedAudioScoringAndRerank(unittest.TestCase):
    def test_chunk_audio_ranges_respects_max_slice_cap(self):
        chunks = local_scorer._chunk_audio_ranges([(10.0, 220.0)], duration=300.0, padding=5.0, max_slice_s=85.0)
        self.assertGreaterEqual(len(chunks), 3)
        for ss, ee in chunks:
            self.assertLessEqual(ee - ss, 100.0)
            self.assertGreaterEqual(ss, 0.0)
            self.assertLessEqual(ee, 300.0)

    def test_compute_ranged_audio_discriminates_loud_burst_and_handles_cancel(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "synth.wav")
            _make_tone_wav(wav, duration_s=120.0)

            bundle = local_scorer.compute_ranged_audio_signals(
                wav,
                [(12.0, 36.0), (68.0, 92.0)],
                120.0,
                is_remote=False,
            )
            self.assertIsNotNone(bundle)
            assert bundle is not None
            loud, excite, burst, valid = bundle
            q_j, _ = local_scorer._window_audio_score(loud, 14.0, 34.0)
            q_e, _ = local_scorer._window_audio_score(excite, 14.0, 34.0)
            l_j, _ = local_scorer._window_audio_score(loud, 70.0, 88.0)
            l_e, _ = local_scorer._window_audio_score(excite, 70.0, 88.0)
            self.assertGreater(l_j + l_e, q_j + q_e + 0.5)
            self.assertTrue(valid[75])

            cancelled = threading.Event()
            cancelled.set()
            with self.assertRaisesRegex(RuntimeError, "CANCELLED_BY_USER"):
                local_scorer.compute_ranged_audio_signals(
                    wav, [(10.0, 30.0)], 120.0, is_remote=False, cancel_event=cancelled
                )

    def test_compute_ranged_audio_tolerates_timeout(self):
        with patch.object(local_scorer.subprocess, "Popen") as mock_popen:
            proc = MagicMock()
            proc.stdout = MagicMock()
            proc.communicate.side_effect = subprocess.TimeoutExpired(cmd="ffmpeg", timeout=2)
            mock_popen.return_value = proc
            res = local_scorer.compute_ranged_audio_signals(
                "https://cdn.example/audio.webm",
                [(10.0, 40.0)],
                8000.0,
                is_remote=True,
                slice_timeout=2.0,
            )
        self.assertIsNone(res)
        proc.kill.assert_called()

    def test_rerank_shortlist_promotes_loud_uses_neutral_median_and_preserves_stream_tags(self):
        n = 150
        loud = [0.05] * n
        excite = [0.05] * n
        burst = [0.05] * n
        valid = [True] * n
        for i in range(60, 80):
            loud[i] = 0.95
            excite[i] = 0.90
            burst[i] = 0.85
        for i in range(100, 140):
            valid[i] = False

        shortlist = [
            {"start_time": 10.0, "end_time": 30.0, "peak_time": 15.0, "_rank_score": 0.40, "signal_tags": ["Reaction"]},
            {"start_time": 55.0, "end_time": 85.0, "peak_time": 60.0, "_rank_score": 0.35, "signal_tags": ["Mediashare", "Reaction"]},
            {"start_time": 105.0, "end_time": 135.0, "peak_time": 115.0, "_rank_score": 0.42, "signal_tags": ["Moment Peak"]},
        ]
        ranked = local_scorer.rerank_shortlist_with_ranged_audio(
            shortlist, (loud, excite, burst, valid), num_clips=3, alpha=0.25
        )
        # Loud mediashare candidate jumps to #1 with Audio Peak preserved beside Mediashare
        self.assertEqual(ranked[0]["start_time"], 55.0)
        self.assertEqual(ranked[0]["signal_tags"][:2], ["Mediashare", "Audio Peak"])
        self.assertGreaterEqual(ranked[0]["peak_time"], 60.0)
        # Uncovered candidate gets neutral median (between quiet and loud), beating quiet candidate
        self.assertEqual(ranked[1]["start_time"], 105.0)
        self.assertEqual(ranked[2]["start_time"], 10.0)

    def test_rerank_shortlist_preserves_sharp_3s_climax_burst(self):
        n = 120
        loud = [0.05] * n
        excite = [0.05] * n
        burst = [0.05] * n
        valid = [True] * n
        # Sharp 3-second victory scream inside a 36s quiet buildup
        for i in range(70, 73):
            loud[i] = 0.98
            excite[i] = 0.95
            burst[i] = 0.95
        shortlist = [
            {"start_time": 10.0, "end_time": 46.0, "peak_time": 20.0, "_rank_score": 0.40, "signal_tags": ["Reaction"]},
            {"start_time": 50.0, "end_time": 86.0, "peak_time": 60.0, "_rank_score": 0.36, "signal_tags": ["Reaction"]},
        ]
        ranked = local_scorer.rerank_shortlist_with_ranged_audio(
            shortlist, (loud, excite, burst, valid), num_clips=2
        )
        self.assertEqual(ranked[0]["start_time"], 50.0)
        self.assertGreater(ranked[0]["_rank_score"], ranked[1]["_rank_score"] + 0.04)

    def test_compute_ranged_audio_cancel_kills_inflight_subprocess_promptly(self):
        cancel_ev = threading.Event()
        killed_procs = []

        class _SlowProc:
            def __init__(self):
                self.stdout = MagicMock()
                self.returncode = None
                self._stop = threading.Event()

            def poll(self):
                return self.returncode

            def kill(self):
                killed_procs.append(self)
                self.returncode = -9
                self._stop.set()

            def wait(self, timeout=None):
                self._stop.wait(timeout=timeout)
                return self.returncode

            def communicate(self, timeout=None):
                self._stop.wait(timeout=timeout or 10.0)
                return b"", b""

        def _trigger_cancel():
            time.sleep(0.15)
            cancel_ev.set()

        t = threading.Thread(target=_trigger_cancel, daemon=True)
        t.start()
        t0 = time.monotonic()
        with patch.object(local_scorer.subprocess, "Popen", side_effect=lambda *a, **k: _SlowProc()):
            with self.assertRaisesRegex(RuntimeError, "CANCELLED_BY_USER"):
                local_scorer.compute_ranged_audio_signals(
                    "https://cdn.example/audio.webm",
                    [(10.0, 40.0), (200.0, 230.0), (400.0, 430.0)],
                    8000.0,
                    is_remote=True,
                    cancel_event=cancel_ev,
                    slice_timeout=10.0,
                )
        elapsed = time.monotonic() - t0
        t.join(timeout=1.0)
        self.assertLess(elapsed, 3.0)
        self.assertGreaterEqual(len(killed_procs), 1)


class TestLongVodIntegration(unittest.TestCase):
    def test_get_highlights_uses_ranged_audio_only_above_2h_and_respects_toggle(self):
        segs = [
            {"start": float(i * 150), "end": float(i * 150 + 30), "text": f"Anjir gila parah momen ke {i}!"}
            for i in range(55)
        ]
        tx_long = {"duration": 8300.0, "segments": segs}
        tx_short = {"duration": 7200.0, "segments": segs[:40]}

        # <= 2h must NOT invoke ranged audio resolver
        with patch.object(highlights, "resolve_audio_stream_source") as mock_res:
            tr_short: dict = {}
            highlights.get_highlights(
                tx_short, num_clips=3, zero_api=True, ranged_audio_url="https://www.youtube.com/watch?v=x", trace=tr_short
            )
            mock_res.assert_not_called()
            self.assertEqual(tr_short["audio_signal"], "none")

        # LUNA_RANGED_AUDIO=off disables ranged audio on > 2h
        with patch.dict(os.environ, {"LUNA_RANGED_AUDIO": "off"}), \
             patch.object(highlights, "resolve_audio_stream_source") as mock_res:
            tr_off: dict = {}
            self.assertFalse(config.ranged_audio_enabled())
            highlights.get_highlights(
                tx_long, num_clips=3, zero_api=True, ranged_audio_url="https://www.youtube.com/watch?v=x", trace=tr_off
            )
            mock_res.assert_not_called()
            self.assertEqual(tr_off["audio_signal"], "none")

        # > 2h with ranged bundle sets audio_signal="ranged" and matches trace['chosen']
        fake_bundle = ([0.1] * 8301, [0.1] * 8301, [0.1] * 8301, [True] * 8301)
        with patch.dict(os.environ, {"LUNA_RANGED_AUDIO": "1"}), \
             patch.object(highlights, "resolve_audio_stream_source", return_value=("https://cdn/a", {"UA": "x"})) as mock_res, \
             patch.object(highlights, "compute_ranged_audio_signals", return_value=fake_bundle) as mock_comp:
            tr_long: dict = {}
            res_long = highlights.get_highlights(
                tx_long, num_clips=3, zero_api=True, ranged_audio_url="https://www.youtube.com/watch?v=x", trace=tr_long
            )
            mock_res.assert_called_once()
            mock_comp.assert_called_once()
            self.assertEqual(tr_long["audio_signal"], "ranged")
            self.assertEqual(len(tr_long["chosen"]), len(res_long["highlights"]))

        # Failure fallback returns shortlist[:num_clips] cleanly with audio_signal="none"
        with patch.dict(os.environ, {"LUNA_RANGED_AUDIO": "1"}), \
             patch.object(highlights, "resolve_audio_stream_source", return_value=None):
            tr_fb: dict = {}
            res_fb = highlights.get_highlights(
                tx_long, num_clips=3, zero_api=True, ranged_audio_url="https://www.youtube.com/watch?v=x", trace=tr_fb
            )
            self.assertEqual(tr_fb["audio_signal"], "none")
            self.assertEqual(len(res_fb["highlights"]), 3)

    def test_pipeline_passes_ranged_audio_url_only_for_long_vod_without_download_audio_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_sec = os.path.join(tmp, "sec.mp4")
            fake_out = os.path.join(tmp, "out.mp4")
            for p in (fake_sec, fake_out):
                with open(p, "wb") as f:
                    f.write(b"0")
            tx = {
                "duration": 8000.0,
                "segments": [{"start": 100.0, "end": 140.0, "text": "momen lucu"}],
                "words": [],
            }
            captured_kwargs = {}

            def fake_get_hl(*args, **kwargs):
                captured_kwargs.update(kwargs)
                return {"highlights": [{"start_time": 100.0, "end_time": 140.0, "score": None, "title": "T"}]}

            with patch.object(pipeline, "_extract_youtube_video_id", return_value="abcDEF12345"), \
                 patch.object(pipeline, "_resolve_local_path", return_value=None), \
                 patch.object(pipeline, "probe_youtube_metadata", return_value={"id": "abcDEF12345", "duration": 8000.0, "heatmap": []}), \
                 patch.object(pipeline, "fetch_native_transcript_only", return_value=tx), \
                 patch.object(pipeline, "download_audio_only") as mock_dl_aud, \
                 patch.object(pipeline, "get_highlights", side_effect=fake_get_hl), \
                 patch.object(pipeline, "download_clip_sections", return_value=[{"path": fake_sec, "start": 94.0, "end": 146.0}]), \
                 patch.object(pipeline, "crop_highlights_local", return_value=[{"start_time": 100.0, "end_time": 140.0, "clip_url": fake_out}]), \
                 patch.object(pipeline, "is_socks_proxy", return_value=False):
                pipeline.generate_shorts(
                    "https://youtu.be/abcDEF12345",
                    num_clips=1,
                    fast_mode=True,
                    zero_api=True,
                    out_dir=tmp,
                )

            mock_dl_aud.assert_not_called()
            self.assertEqual(captured_kwargs.get("ranged_audio_url"), "https://youtu.be/abcDEF12345")

    def test_get_highlights_local_file_via_ranged_audio_url_uses_is_remote_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            wav = os.path.join(tmp, "local_long.wav")
            _make_tone_wav(wav, duration_s=120.0)
            segs = [
                {"start": 10.0, "end": 40.0, "text": "Anjir gila parah momen satu!"},
                {"start": 65.0, "end": 95.0, "text": "Astaga meledak momen dua!"},
            ]
            tx = {"duration": 8300.0, "segments": segs}
            tr: dict = {}
            with patch.dict(os.environ, {"LUNA_RANGED_AUDIO": "1"}):
                res = highlights.get_highlights(
                    tx, num_clips=2, zero_api=True, ranged_audio_url=wav, trace=tr
                )
            self.assertEqual(tr["audio_signal"], "ranged")
            self.assertEqual(len(res["highlights"]), 2)


if __name__ == "__main__":
    unittest.main()
