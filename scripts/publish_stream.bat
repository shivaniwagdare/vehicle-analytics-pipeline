@echo off
REM Loops an MP4 into MediaMTX as a fake live camera.  Usage: scripts\publish_stream.bat traffic.mp4
set VIDEO=%1
if "%VIDEO%"=="" set VIDEO=traffic.mp4
ffmpeg -re -stream_loop -1 -i "%VIDEO%" -an -c:v libx264 -preset veryfast -tune zerolatency -pix_fmt yuv420p -f rtsp -rtsp_transport tcp rtsp://localhost:8554/live
