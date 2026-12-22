import os
import tempfile
import unittest
from unittest import mock

import jobs


class PresetFormatTests(unittest.TestCase):
    def test_height_limit_in_every_branch(self):
        spec = jobs.preset_format(1080, "mp4")["spec"]
        self.assertIn("[height<=1080]", spec)
        self.assertTrue(spec.endswith("/bv*+ba/b"), "sınır karşılanamazsa yine de bir şey insin")

    def test_mp4_prefers_h264(self):
        choice = jobs.preset_format(720, "mp4")
        self.assertTrue(choice["spec"].startswith("bv*[height<=720][vcodec^=avc]+ba[ext=m4a]"))
        self.assertEqual(choice["merge"], "mp4")

    def test_best_has_no_limit(self):
        self.assertNotIn("height", jobs.preset_format(0, "mkv")["spec"])
        self.assertEqual(jobs.preset_format(0, "mkv")["merge"], "mkv")

    def test_audio_only(self):
        choice = jobs.preset_format(mode="audio", audio_format="m4a")
        self.assertEqual(choice["audio"], "m4a")
        self.assertTrue(choice["spec"].startswith("bestaudio"))
        self.assertEqual(jobs.preset_format(mode="audio", audio_format="wav")["audio"], "mp3")

    def test_audio_postprocessor_in_opts(self):
        job = jobs.Job(page_url="https://a.test", audio_format="mp3")
        opts, cleanup = jobs.build_ydl_opts(job, "C:/tmp")
        cleanup()
        self.assertEqual(opts["postprocessors"][0]["preferredcodec"], "mp3")


class StreamReadingTests(unittest.TestCase):
    def test_carriage_return_lines_arrive_before_stream_closes(self):
        """ffmpeg ilerlemeyi yalnız \\r ile yazar; satırlar akış kapanmadan okunabilmeli."""
        import queue
        import threading
        import time
        r, w = os.pipe()
        reader_end = os.fdopen(r, "rb", buffering=0)
        sink = queue.Queue()
        threading.Thread(target=jobs._drain, args=(reader_end, sink), daemon=True).start()
        os.write(w, b"frame= 10 size= 1024KiB time=00:00:10.00 bitrate=1\r")
        os.write(w, b"frame= 20 size= 2048KiB time=00:00:20.00 bitrate=1\r")
        got, deadline = [], time.time() + 3
        while len(got) < 2 and time.time() < deadline:
            try:
                got.append(sink.get(timeout=0.2))
            except queue.Empty:
                pass
        os.close(w)
        self.assertEqual(len(got), 2, "\\r ile ayrılan satırlar akış açıkken gelmedi")
        self.assertIn(b"time=00:00:20.00", got[1])

    def test_speed_from_ffmpeg_size(self):
        meter = jobs.RateMeter()
        self.assertIsNone(meter.feed("frame=1 size=    1024KiB time=00:00:01.00", now=10.0))
        speed = meter.feed("frame=2 size=    3072KiB time=00:00:02.00", now=11.0)
        self.assertAlmostEqual(speed, 2048 * 1024, delta=1)


class PickTests(unittest.TestCase):
    def test_specific_site_page_first_then_media(self):
        job = jobs.Job(page_url="https://www.youtube.com/watch?v=jNQXAC9IVRw",
                       media_url="https://rr1.googlevideo.com/videoplayback?x=1")
        self.assertEqual(jobs.candidate_urls(job), [job.page_url, job.media_url])

    def test_unknown_site_media_first(self):
        job = jobs.Job(page_url="https://ornek-site.test/izle", media_url="https://cdn.ornek.test/a.m3u8")
        self.assertEqual(jobs.candidate_urls(job), [job.media_url, job.page_url])

    def test_resolved_url_tried_first(self):
        job = jobs.Job(page_url="https://ornek-site.test/izle", media_url="https://cdn.ornek.test/a.m3u8",
                       resolved_url="https://ornek-site.test/izle")
        self.assertEqual(jobs.candidate_urls(job), [job.page_url, job.media_url])

    def test_no_media_uses_page(self):
        job = jobs.Job(page_url="https://ornek-site.test/izle")
        self.assertEqual(jobs.candidate_urls(job), [job.page_url])

    def test_failed_specific_extractor_falls_back_to_media(self):
        job = jobs.Job(page_url="https://www.youtube.com/watch?v=jNQXAC9IVRw",
                       media_url="https://cdn.ornek.test/a.mp4")
        tried = []

        class FakeYDL:
            def __init__(self, opts):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def extract_info(self, url, download):
                tried.append(url)
                if "youtube" in url:
                    raise Exception("ERROR: Sign in to confirm")
                return {"title": "t", "ext": "mp4"}

        with mock.patch.object(jobs.yt_dlp, "YoutubeDL", FakeYDL):
            url, info = jobs.probe(job)
        self.assertEqual(url, job.media_url)
        self.assertEqual(tried, [job.page_url, job.media_url])


class NamingTests(unittest.TestCase):
    def test_clean_file_name(self):
        self.assertEqual(jobs.clean_file_name("  Ders 3: Giriş / Temeller  "), "Ders 3_ Giriş _ Temeller")
        self.assertEqual(jobs.clean_file_name("..\\..\\gizli"), "gizli")
        self.assertEqual(jobs.clean_file_name("CON"), "CON_")
        self.assertEqual(jobs.clean_file_name("nul.txt"), "nul.txt")
        self.assertEqual(jobs.clean_file_name("Bölüm 10.mp4"), "Bölüm 10")
        self.assertEqual(jobs.clean_file_name("..."), "")
        self.assertEqual(jobs.clean_file_name(None), "")

    def test_unique_local_stem_skips_existing_but_not_partials(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "Ders.mp4"), "w").close()
            open(os.path.join(d, "Ders (2).mkv"), "w").close()
            open(os.path.join(d, "Yarım.mp4.part"), "w").close()
            self.assertEqual(jobs.unique_local_stem(d, "Ders"), "Ders (3)")
            self.assertEqual(jobs.unique_local_stem(d, "Yarım"), "Yarım")
            self.assertEqual(jobs.unique_local_stem(d, "Yeni"), "Yeni")

    def test_payload_file_name_is_cleaned(self):
        job = jobs.job_from_payload({"pageUrl": "https://a.test", "fileName": "a/b?.mp4"})
        self.assertEqual(job.file_name, "a_b_")

    def test_same_name_twice_downloads_twice(self):
        """Aynı adla ikinci indirme atlanmamalı: '(2)' adıyla yeniden indirilmeli."""
        downloads = []

        class FakeYDL:
            def __init__(self, opts):
                self.params = dict(opts)

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def extract_info(self, url, download):
                return {"title": "Ders", "ext": "mp4"}

            def process_ie_result(self, info, download):
                path = self.params["outtmpl"]["default"].replace("%(ext)s", "mp4").replace("%%", "%")
                open(path, "w").close()
                downloads.append(path)
                return dict(info, filepath=path)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(jobs.yt_dlp, "YoutubeDL", FakeYDL):
            job = lambda: jobs.Job(page_url="https://kurs.test/izle", media_url="https://cdn.test/a.m3u8",
                                   title="Ders", file_name="Bölüm 1")
            _, first = jobs.run_local(job(), d)
            _, second = jobs.run_local(job(), d)
        self.assertEqual(os.path.basename(first), "Bölüm 1.mp4")
        self.assertEqual(os.path.basename(second), "Bölüm 1 (2).mp4")
        self.assertEqual(len(downloads), 2)


class CookieAndOptsTests(unittest.TestCase):
    def test_cookie_file_format(self):
        path = jobs.write_cookie_file([
            {"name": "ad", "value": "deger", "domain": ".ornek.com", "path": "/", "secure": True,
             "expirationDate": 1999999999.5},
            {"name": "h", "value": "1", "domain": "www.ornek.com", "hostOnly": True},
        ])
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        finally:
            os.remove(path)
        self.assertIn(".ornek.com\tTRUE\t/\tTRUE\t1999999999\tad\tdeger", lines)
        self.assertIn("www.ornek.com\tFALSE\t/\tFALSE\t0\th\t1", lines)

    def test_empty_cookies(self):
        self.assertIsNone(jobs.write_cookie_file([]))

    def test_build_opts_headers_and_cleanup(self):
        job = jobs.Job(page_url="https://a.test", referer="https://a.test/p", user_agent="UA",
                       cookies=[{"name": "a", "value": "b", "domain": ".a.test"}])
        opts, cleanup = jobs.build_ydl_opts(job, "C:/tmp")
        self.assertEqual(opts["http_headers"]["Referer"], "https://a.test/p")
        self.assertEqual(opts["http_headers"]["User-Agent"], "UA")
        self.assertTrue(os.path.exists(opts["cookiefile"]))
        cleanup()
        self.assertFalse(os.path.exists(opts["cookiefile"]))


    def test_stem_prefers_file_name_then_tab_title_for_media(self):
        job = jobs.Job(page_url="https://a.test/izle", media_url="https://cdn.a.test/index.m3u8", title="Sekme")
        self.assertEqual(jobs.pick_stem(job, job.media_url, {"title": "index"}), "Sekme")
        self.assertEqual(jobs.pick_stem(job, job.page_url, {"title": "Sayfa"}), "Sayfa")
        job.file_name = "Benim adım"
        self.assertEqual(jobs.pick_stem(job, job.media_url, {"title": "index"}), "Benim adım")

    def test_media_referer_used_only_for_media_url(self):
        job = jobs.Job(page_url="https://site.test/izle", media_url="https://cdn.test/a.m3u8",
                       referer="https://site.test/izle", media_referer="https://player.test/embed/1")
        opts, cleanup = jobs.build_ydl_opts(job, "C:/tmp", url=job.media_url)
        cleanup()
        self.assertEqual(opts["http_headers"]["Referer"], "https://player.test/embed/1")
        opts, cleanup = jobs.build_ydl_opts(job, "C:/tmp", url=job.page_url)
        cleanup()
        self.assertEqual(opts["http_headers"]["Referer"], "https://site.test/izle")

    def test_payload_carries_media_referer(self):
        job = jobs.job_from_payload({"pageUrl": "https://a.test", "mediaReferer": "https://b.test/"})
        self.assertEqual(job.media_referer, "https://b.test/")

    def test_cancel_stops_before_next_candidate(self):
        import threading
        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(jobs.JobError):
            jobs.run_local(jobs.Job(page_url="https://a.test"), "C:/tmp", cancel_event=cancel)


    def test_prefer_media_puts_selected_stream_first(self):
        job = jobs.Job(page_url="https://www.youtube.com/watch?v=jNQXAC9IVRw",
                       media_url="https://cdn.test/secilen.m3u8", prefer_media=True)
        self.assertEqual(jobs.candidate_urls(job)[0], job.media_url)

    def test_first_entry_of_playlist(self):
        info = {"_type": "playlist", "entries": [None, {"title": "ilk", "ext": "mp4"}, {"title": "iki"}]}
        self.assertEqual(jobs.first_entry(info)["title"], "ilk")
        self.assertIsNone(jobs.first_entry({"_type": "playlist", "entries": []}))
        self.assertEqual(jobs.first_entry({"title": "tek"})["title"], "tek")


class DriveTests(unittest.TestCase):
    def test_rclone_quota_error_is_explained(self):
        raw = ("ERROR : googleapi: Error 403: Quota exceeded for quota metric 'Queries', "
               '{"reason": "RATE_LIMIT_EXCEEDED"}, rateLimitExceeded')
        msg = jobs.drive_error(raw)
        self.assertIn("kota", msg.lower())
        self.assertNotIn("{", msg)
        self.assertIn("istemci", msg.lower())

    def test_rclone_other_error_keeps_last_line(self):
        self.assertIn("disk dolu", jobs.drive_error("\n".join(["bir", "iki", "ERROR : disk dolu"])))

    def test_connect_drive_passes_own_client(self):
        calls = []
        ok = mock.Mock(returncode=0, stdout="", stderr="")
        with mock.patch.object(jobs, "require_rclone", return_value="rclone"), \
             mock.patch.object(jobs, "_run", side_effect=lambda a, timeout=0: calls.append(a) or ok), \
             mock.patch.object(jobs, "remote_ready", return_value=True):
            jobs.connect_drive("gdrive", client_id="cid.apps.googleusercontent.com", client_secret="sec")
        self.assertIn("client_id=cid.apps.googleusercontent.com", calls[0])
        self.assertIn("client_secret=sec", calls[0])

    def test_unique_drive_name_never_overwrites(self):
        listing = mock.Mock(returncode=0, stdout="\n".join(["Film.mkv", "Film (2).mkv", "Baska.ts"]))
        with mock.patch.object(jobs, "_run", return_value=listing):
            self.assertEqual(jobs.unique_drive_name("rclone", "gdrive", "VI", "Film.mkv"), "Film (3).mkv")
            self.assertEqual(jobs.unique_drive_name("rclone", "gdrive", "VI", "Yeni.mkv"), "Yeni.mkv")

    def test_safe_name(self):
        self.assertEqual(jobs.safe_name('a/b:c?', "mkv"), "a_b_c_.mkv")
        self.assertEqual(jobs.safe_name("", "mp4"), "video.mp4")

    def test_drive_file_id(self):
        self.assertEqual(jobs.drive_file_id("https://drive.google.com/file/d/1AbCdEfGhIjK/view?usp=sharing"),
                         "1AbCdEfGhIjK")
        self.assertEqual(jobs.drive_file_id("https://drive.google.com/open?id=1AbCdEfGhIjK"), "1AbCdEfGhIjK")
        self.assertIsNone(jobs.drive_file_id("https://youtube.com/watch?v=x"))

    def test_missing_rclone_gives_turkish_error(self):
        with mock.patch.object(jobs, "rclone_path", return_value=None):
            with self.assertRaises(jobs.JobError) as ctx:
                jobs.stream_to_drive(jobs.Job(page_url="https://a.test"), "gdrive", "VideoIndirici")
        self.assertIn("rclone", str(ctx.exception))

    def test_parse_progress(self):
        self.assertEqual(jobs.parse_progress("[download]  42.5% of 10MiB", None)[0], 0.425)
        ratio, note = jobs.parse_progress("frame=1 size=  2048KiB time=00:00:30.00 bitrate=1", 60)
        self.assertAlmostEqual(ratio, 0.5)
        self.assertIn("2048", note)
        self.assertEqual(jobs.parse_progress("baska satir", 60), (None, None))


class StreamWorkdirTests(unittest.TestCase):
    def test_fragments_go_to_private_temp_dir(self):
        """Uygulama System32'den açılsa da yt-dlp parçaları yazılabilir, işe özel bir klasöre düşer."""
        seen = {}

        def fake_popen(args, **kwargs):
            seen["cwd"] = kwargs.get("cwd")
            with open(os.path.join(seen["cwd"], "--Frag1"), "wb") as f:
                f.write(b"x")
            raise OSError("dur")

        with mock.patch("jobs.require_rclone", return_value="rclone"), \
                mock.patch("jobs.probe", return_value=("https://a.test/v.m3u8", {"title": "v", "ext": "mp4"})), \
                mock.patch("jobs._delete_partial"), mock.patch("jobs.subprocess.Popen", fake_popen):
            with self.assertRaises(jobs.JobError):
                jobs.stream_to_drive(jobs.Job(page_url="https://a.test/v.m3u8"), "r", "f")
        self.assertNotEqual(os.path.abspath(seen["cwd"]), os.getcwd())
        self.assertFalse(os.path.exists(seen["cwd"]))


if __name__ == "__main__":
    unittest.main()
