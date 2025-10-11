#!/usr/bin/env python3
# remove_pgs_subtitles/plugin.py
"""
Unmanic plugin: Remove PGS Subtitles

Uses the on_worker_process runner to probe the source file (ffprobe) and,
based on settings, either removes only PGS subtitles or removes all subtitles.
"""
import logging
import json
import shlex
import subprocess

from unmanic.libs.unplugins.settings import PluginSettings

logger = logging.getLogger("Unmanic.Plugin.RemovePGS")


class Settings(PluginSettings):
    settings = {
        "Remove only PGS subtitles": True,
        "Always remux (even if no PGS found)": False,
        "FFmpeg executable": "ffmpeg",
        "FFprobe executable": "ffprobe",
        "Max muxing queue size": 10240
    }


def _run_ffprobe(ffprobe_exe, path):
    """
    Run ffprobe and return parsed JSON or None on failure.
    """
    cmd = [ffprobe_exe, "-show_streams", "-print_format", "json", "-v", "quiet", path]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    except Exception:
        logger.exception("Failed to run ffprobe")
        return None
    if proc.returncode != 0 or not proc.stdout:
        logger.debug("ffprobe returned non-zero: %s", proc.returncode)
        return None
    try:
        return json.loads(proc.stdout)
    except Exception:
        logger.exception("ffprobe output is not valid JSON")
        return None


def on_worker_process(data):
    """
    Worker runner: build an ffmpeg exec_command to remux the file according to settings.
    Sets data['exec_command'] to the shell command string if remuxing is required.
    """
    settings = Settings(library_id=data.get("library_id"))
    ffmpeg_exe = settings.get_setting("FFmpeg executable") or "ffmpeg"
    ffprobe_exe = settings.get_setting("FFprobe executable") or "ffprobe"
    max_mux_queue = settings.get_setting("Max muxing queue size") or 10240
    always_remux = bool(settings.get_setting("Always remux (even if no PGS found)"))
    remove_only_pgs = bool(settings.get_setting("Remove only PGS subtitles"))

    file_in = data.get("file_in")
    file_out = data.get("file_out")

    if not file_in or not file_out:
        logger.debug("No file_in/file_out in data; skipping")
        return

    probe = _run_ffprobe(ffprobe_exe, file_in)
    if not probe or "streams" not in probe:
        logger.debug("Unable to probe file or no streams found; skipping: %s", file_in)
        return

    subtitle_index = 0
    found_pgs = False
    found_any_subtitle = False

    # Base ffmpeg args
    args_parts = [
        "-hide_banner", "-loglevel", "info",
        "-i", file_in,
        "-strict", "-2",
        "-max_muxing_queue_size", str(max_mux_queue),
        "-map", "0",
        "-c:v", "copy",
        "-c:a", "copy"
    ]

    # Iterate streams and decide per-subtitle action
    for stream in probe.get("streams", []):
        if stream.get("codec_type") != "subtitle":
            continue

        found_any_subtitle = True
        codec_name = stream.get("codec_name", "")

        if remove_only_pgs:
            # Keep non-PGS subs (copy), drop PGS subs
            if codec_name == "hdmv_pgs_subtitle":
                logger.info("Detected PGS subtitle (will remove): s index=%s", subtitle_index)
                args_parts.extend(["-map", f"-0:s:{subtitle_index}"])
                found_pgs = True
            else:
                # preserve other subtitle streams
                args_parts.extend([f"-c:s:{subtitle_index}", "copy"])
        else:
            # remove_all_subtitles: drop every subtitle stream
            logger.info("Removing subtitle stream (all-subs mode): s index=%s codec=%s", subtitle_index, codec_name)
            args_parts.extend(["-map", f"-0:s:{subtitle_index}"])

        subtitle_index += 1

    # Decide whether to remux:
    # - If removing only PGS: remux if we found PGS or Always remux enabled
    # - If removing all subtitles: remux if there is any subtitle or Always remux enabled
    if remove_only_pgs:
        if not found_pgs and not always_remux:
            logger.debug("No PGS subtitles found and Always remux disabled — nothing to do for: %s", file_in)
            return
    else:
        if not found_any_subtitle and not always_remux:
            logger.debug("No subtitles found and Always remux disabled — nothing to do for: %s", file_in)
            return

    # Build the final shell command (safely shell-quoted)
    command_list = [ffmpeg_exe] + args_parts + ["-y", file_out]
    cmd_shell = " ".join(shlex.quote(p) for p in command_list)

    logger.info("Remove PGS plugin will run: %s", cmd_shell)
    data["exec_command"] = cmd_shell
    return
