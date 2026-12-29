.DEFAULT_GOAL := all
GS ?= $(HOME)/src/gssquared
ACME ?= $(HOME)/src/acme/build/bin/acme
LIB = $(GS)/build/lib
CPPFLAGS += -I$(GS)/src -I$(GS)/vendored/SDL/include
CXXFLAGS += -std=c++20 -O2 -MMD -MP

build/board.o: board.cpp Makefile
	@mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@
build/EventTimer.o: $(GS)/src/util/EventTimer.cpp Makefile
	@mkdir -p build
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c $< -o $@
build/board: build/board.o build/EventTimer.o
	$(CXX) $(LDFLAGS) $^ -L$(LIB) -Wl,-rpath,$(LIB) -lSDL3 -o $@

-include build/board.d build/EventTimer.d

.PHONY: all verify run
all: verify build/board
build/missile.asm: listing.py MissileCommand.html
	@mkdir -p build
	python3 listing.py > $@.tmp && mv $@.tmp $@
build/missile.bin: build/missile.asm
	$(ACME) -f plain -o $@ $<
verify: build/missile.bin
	python3 verify.py
run: all
	./build/board

.PHONY: test
test: all
	./build/board --test
	SDL_VIDEODRIVER=dummy SDL_RENDER_DRIVER=software SDL_AUDIODRIVER=dummy ./build/board --smoke

# Native 65816 GS/OS application and startup disk.
MERLIN32 ?= $(HOME)/src/Merlin32_v1.2_b2/MacOs/Merlin32
MERLIN_LIB ?= $(HOME)/src/Merlin32_v1.2_b2/Library
CP2 ?= $(HOME)/src/cp2_1.0.5_osx-x64_sc/cp2
TEMPLATE ?= assets/template.2mg
GSSQUARED ?= $(GS)/build/GSSquared
GS2_PY ?= $(GS)/clients/python/src
PNG_PREFIX ?= $(if $(wildcard /opt/homebrew/include/png.h),/opt/homebrew,/usr/local)
TITLE := build/iigs/title-card.shr
# Only the explicit border profiler needs the colored build.
PROFILE ?= $(if $(filter iigs-profile,$(MAKECMDGOALS)),1,0)
ifneq ($(PROFILE),0)
ifneq ($(PROFILE),1)
$(error PROFILE must be 0 or 1)
endif
endif
READS ?= shr
ifeq ($(filter arcade shr,$(READS)),)
$(error READS must be arcade or shr)
endif
SHRREADS := $(if $(filter shr,$(READS)),1,0)
WARN ?= sprite
WARN_rom := 0
WARN_sprite := 1
WARN_base := 2
ifeq ($(WARN_$(WARN)),)
$(error WARN must be sprite, base or rom)
endif
CLEAR ?= dp
WIPE_loop := 0
WIPE_sta := 1
WIPE_pea := 2
WIPE_dp := 3
ifeq ($(WIPE_$(CLEAR)),)
$(error CLEAR must be loop, sta, pea or dp)
endif
IIGS := build/iigs
ifneq ($(READS)-$(WARN)-$(CLEAR),shr-sprite-dp)
IIGS := $(IIGS)/variants/$(READS)-$(WARN)-$(CLEAR)
endif
ifeq ($(PROFILE),1)
IIGS := $(IIGS)/profile
endif
SYS16 := $(IIGS)/gsos/MISSILE.SYS16
DISK_NAME := MissileCommand$(if $(filter 1,$(PROFILE)),-Profile).2mg
export IIGS_DISK := $(IIGS)/$(DISK_NAME)
.PHONY: iigs iigs-app iigs-image iigs-run
iigs: $(IIGS_DISK)
iigs-app: $(SYS16)
iigs-image: iigs
	cp "$(IIGS_DISK)" "build/$(DISK_NAME).tmp"
	cmp "$(IIGS_DISK)" "build/$(DISK_NAME).tmp"
	mv "build/$(DISK_NAME).tmp" "build/$(DISK_NAME)"
iigs-run: iigs
	"$(GSSQUARED)" -p 5 -ds7d1="$(abspath $(IIGS_DISK))"

build/iigs/title: iigs/title.cpp Makefile
	@mkdir -p build/iigs
	$(CXX) $(CXXFLAGS) -I"$(PNG_PREFIX)/include" $< $(LDFLAGS) -L"$(PNG_PREFIX)/lib" -lpng -o $@

$(TITLE): build/iigs/title assets/marquee-restored.png
	$^ $@ build/iigs/title-card.png

$(SYS16): build/missile.asm va-missile-command/MissileCommand $(TITLE) $(wildcard iigs/*.s) \
		iigs/assemble.py iigs/port.py iigs/sprites.py iigs/scores.py iigs/doc.py $(MERLIN32) Makefile
	python3 iigs/assemble.py "$(IIGS)" "$(MERLIN32)" "$(MERLIN_LIB)" \
		--profile $(PROFILE) --wipe $(WIPE_$(CLEAR)) --warn $(WARN_$(WARN)) --shrreads $(SHRREADS)

$(IIGS_DISK): $(SYS16) $(TEMPLATE) iigs/disk.py
	python3 iigs/disk.py "$(CP2)" "$(TEMPLATE)" "$(SYS16)" "$@"

.PHONY: iigs-check iigs-scores iigs-handoff iigs-relocate
iigs-check: iigs all
	./build/board --test
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/check.py "$(GSSQUARED)"

iigs-scores: iigs
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/scorecheck.py "$(GSSQUARED)"

iigs-handoff: iigs
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/handoff.py "$(GSSQUARED)"

iigs-relocate: iigs
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/relocate.py "$(GSSQUARED)" \
		"$(MERLIN32)" "$(MERLIN_LIB)" "$(CP2)" "$(TEMPLATE)"

.PHONY: iigs-audio
iigs-audio: iigs
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/audio.py "$(GSSQUARED)"

.PHONY: iigs-timing
iigs-timing: iigs
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/timing.py "$(GSSQUARED)" $(TIMING_ARGS)

.PHONY: iigs-profile
iigs-profile: iigs
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/phases.py "$(GSSQUARED)"

.PHONY: iigs-clear iigs-clears
iigs-clear: iigs
	IIGS="$(IIGS)" PYTHONPATH="$(GS2_PY)" python3 -u iigs/clears.py "$(GSSQUARED)" "$(CLEAR)"

iigs-clears:
	$(MAKE) iigs-clear CLEAR=loop
	$(MAKE) iigs-clear CLEAR=sta
	$(MAKE) iigs-clear CLEAR=pea
	$(MAKE) iigs-clear CLEAR=dp
