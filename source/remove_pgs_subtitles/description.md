# Remove PGS Subtitles

This plugin remuxes media files and removes PGS (hdmv_pgs_subtitle) subtitle streams.
It probes the input file using ffprobe, builds an ffmpeg remux command that excludes
PGS subtitle streams and instructs Unmanic to run that command.

Settings:
- Remove only PGS subtitles (default: True)
- Always remux (even if no PGS found) (default: False)
- FFmpeg and FFprobe executable paths
