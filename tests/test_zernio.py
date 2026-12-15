"""Zernio analytics map onto stats.csv numbers and analytics.jsonl fields; unknown stays out."""

import pytest

from ralphy import files, model, zernio

REEL = {"impressions": 2601, "views": 2601, "reach": 1956, "likes": 50, "comments": 2, "shares": 11, "saves": 40,
        "igReelsAvgWatchTime": 5852, "igReelsVideoViewTotalTime": 11763191, "reelsSkipRate": 52.2,
        "videoDurationSeconds": 10}


def test_stats_row_takes_the_five_numbers():
    assert zernio.stats_row(REEL) == {"views": 2601, "likes": 50, "comments": 2, "shares": 11, "saves": 40}


def test_stats_row_falls_back_to_impressions_and_leaves_unknown_empty():
    row = zernio.stats_row({"impressions": 10})
    assert row["views"] == 10 and row["likes"] is None and row["saves"] is None


def test_analytics_row_converts_watch_time_and_skip_rate():
    row = zernio.analytics_row(REEL)
    assert row["avg_watch_s"] == 5.85
    assert row["avg_watched"] == 0.585
    assert row["watch_time_s"] == 11763
    assert row["stayed"] == 0.478
    assert row["duration_s"] == 10.0 and row["views"] == 2601 and row["source"] == "zernio"


def test_analytics_row_without_watch_numbers_is_none():
    assert zernio.analytics_row({"videoDurationSeconds": 10}) is None


@pytest.mark.parametrize("custom_cover", [True, False])
def test_instagram_post_uses_saved_cover_or_selected_frame(ralphy_env, monkeypatch, custom_cover):
    home = ralphy_env["home"]
    account = model.create_account("Studio")
    video, _ = model.create_content(account.slug, "Video")
    video.render_file.write_bytes(b"video")
    if custom_cover:
        (video.path / "cover.jpg").write_bytes(b"cover")
    files.write_csv(account.posts_path, model.POSTS_COLUMNS, [
        {"id": "p_cover", "platform": "instagram", "handle": "@studio", "status": "planned",
         "content": video.id, "render": video.render_file.relative_to(home).as_posix()},
    ])

    class Client:
        def upload(self, path):
            return f"https://media.example/{path.name}"

        def call(self, method, path, *, body=None):
            if (method, path) == ("GET", "/accounts"):
                return {"accounts": [{"_id": "account", "platform": "instagram", "username": "studio"}]}
            assert (method, path) == ("POST", "/posts")
            assert body["publishNow"] is True
            expected = {"instagramThumbnail": "https://media.example/cover.jpg"} if custom_cover else {
                "thumbOffset": 2800,
            }
            assert body["platforms"] == [{"platform": "instagram", "accountId": "account",
                                          "platformSpecificData": expected}]
            return {"post": {"_id": "remote", "platforms": [{"platformPostUrl": "https://ig.test/reel/123"}]}}

    monkeypatch.setattr(zernio.covers, "best_offset", lambda path: 2800)
    result = zernio.schedule_post("p_cover", home=home, client=Client(), now=True)
    assert result["status"] == "published"
