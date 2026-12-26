CC = gcc
CFLAGS = -O2 -Wall -Wextra -std=gnu11 -Isrc -Ibuild $(shell pkg-config --cflags wayland-client wayland-egl egl gl libpulse fftw3f)
LDFLAGS = $(shell pkg-config --libs wayland-client wayland-egl egl gl libpulse fftw3f) -lm -lpthread

XDG_SHELL_XML = /usr/share/wayland-protocols/stable/xdg-shell/xdg-shell.xml
LAYER_SHELL_XML = protocols/wlr-layer-shell-unstable-v1.xml

PROTO_HDRS = build/xdg-shell-client-protocol.h build/wlr-layer-shell-unstable-v1-client-protocol.h
PROTO_SRCS = build/xdg-shell-protocol.c build/wlr-layer-shell-unstable-v1-protocol.c

SRCS = src/main.c src/config.c src/audio.c src/renderer.c $(PROTO_SRCS)

all: ember-wallpaper

build:
	mkdir -p build

build/xdg-shell-client-protocol.h: $(XDG_SHELL_XML) | build
	wayland-scanner client-header $< $@

build/xdg-shell-protocol.c: $(XDG_SHELL_XML) | build
	wayland-scanner private-code $< $@

build/wlr-layer-shell-unstable-v1-client-protocol.h: $(LAYER_SHELL_XML) | build
	wayland-scanner client-header $< $@

build/wlr-layer-shell-unstable-v1-protocol.c: $(LAYER_SHELL_XML) | build
	wayland-scanner private-code $< $@

ember-wallpaper: $(PROTO_HDRS) $(SRCS) src/config.h src/audio.h src/renderer.h
	$(CC) $(CFLAGS) $(SRCS) -o $@ $(LDFLAGS)

clean:
	rm -rf build ember-wallpaper

.PHONY: all clean
