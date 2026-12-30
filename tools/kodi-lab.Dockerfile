FROM debian:trixie-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    kodi kodi-pvr-iptvsimple xvfb xauth libgl1-mesa-dri mesa-utils dbus-x11 \
    ffmpeg python3 imagemagick ca-certificates fonts-dejavu-core && \
    rm -rf /var/lib/apt/lists/* && useradd -m -u 1000 kodi-lab
USER kodi-lab
ENV HOME=/home/kodi-lab LIBGL_ALWAYS_SOFTWARE=1
WORKDIR /home/kodi-lab
CMD ["timeout","--kill-after=15s","10m","xvfb-run","-a","-s","-screen 0 1280x720x24","python3","-u","/repo/tools/kodi_lab.py","/results","/repo/docs"]
