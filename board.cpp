// Hardware reference: Aaron Giles, MAME src/mame/atari/missile.cpp (BSD-3-Clause).
#include <algorithm>
#include <cstring>
#include <fstream>
#include <functional>
#include <stdexcept>
#include <string>
#include <vector>
#include "cpus/base_6502.cpp"

// Standalone host for the GSSquared NMOS core. No Apple II MMU or debugger.
cpu_state::cpu_state(processor_type, size_t) {
    full_db = full_pc = sp = a = x = y = p = d = 0;
    E = 1;
}
cpu_state::~cpu_state() = default;
uint64_t debug_level = 0;
struct BoardClock : NClock {
    // Publish each bus cycle so MADSEL can distinguish the final access.
    BoardClock() { fast_cycles_rem = 1; }
    void slow_incr_cycles() override { fast_cycles_rem = 1; }
};

using Byte = uint8_t;
constexpr int W = 256, H = 231;
struct Board : MMU {
    BoardClock clk;
    CPU6502Core<CPU6502Traits,TraceDisabled,FetchCacheNone> core{&clk};
    cpu_state cpu{PROCESSOR_6502};
    Byte ram[16384]{}, rom[12288]{}, pokey[16]{};
    Byte in0 = 255, in1 = 0x67, output = 0x40, x = 0, y = 0;
    uint32_t palette[8]{}, pixels[H][W]{};
    int line = 0, watchdog = 0, resets = 0, acks = 0, plots = 0;
    uint64_t target = 0, mad = UINT64_MAX;
    bool irq = false, stall = false;
    unsigned random = 1;

    Board() : MMU(256,256) {
        std::ifstream file("build/missile.bin",std::ios::binary);
        if (!file.read(reinterpret_cast<char*>(rom), sizeof rom) || file.peek()!=EOF)
            throw std::runtime_error("Expected 12 KiB in build/missile.bin");
        cpu.mmu = this;
        cpu.core = &core;
        cpu.sp = 0x100;
        core.reset(&cpu);
    }

    // The bottom 32 rows interleave the extra plane in even and odd bytes.
    static int plane(int p) {
        return 0x200 + ((p >> 8) & 15)*64 + ((p & 255)/8)*2 + ((p >> 12)&1);
    }
    int color(int p) const {
        int bits = ram[p/4] >> (p&3);
        int c = ((bits & 16)>>2) | ((bits & 1)<<1);
        return p < 0xe000 ? c : c | ((ram[plane(p)] >> (p&7))&1);
    }
    static void bit(Byte& b, int n, bool on) {
        b = on ? b | (1<<n) : b & ~(1<<n);
    }
    Byte vp_read(uint32_t a) override { return read(a); }
    Byte read(uint32_t addr) override {
        int p = addr & 0xffff;
        if (clk.get_cycles() == mad) {
            stall = p >= 0xe000;
            return (color(p)<<5) | (stall ? 31 : 63);
        }
        int a = p & 0x7fff;
        if (a < 0x4000) return ram[a];
        if (a >= 0x5000) return rom[a-0x5000];
        if (a < 0x4800) {
            if ((a&15)==8) return 0x77;
            if ((a&15)==10) {
                random = random*1664525u + 1013904223u;
                return random >> 24;
            }
        }
        switch (a>>8) {
            case 0x48: return output&1 ? (y<<4)|(x&15) : in0;
            case 0x49: return in1 | (line<24 ? 128 : 0);
            case 0x4a: return 0x80; // English, one coin per credit
        }
        return 255;
    }
    void write(uint32_t addr, Byte v) override {
        int p = addr & 0xffff;
        if (clk.get_cycles() == mad) {
            ++plots;
            bit(ram[p/4], p&3, v&64);
            bit(ram[p/4], (p&3)+4, v&128);
            stall = p >= 0xe000;
            if (stall) bit(ram[plane(p)],p&7,v&32);
            return;
        }
        int a = p & 0x7fff;
        if (a < 0x4000) ram[a] = v;
        else if (a < 0x4800) pokey[a&15] = v;
        else switch (a>>8) {
            case 0x48: output = v; break;
            case 0x4b:
                palette[a&7] = 0xff000000u | (v&8 ? 0 : 0xff0000) |
                    (v&4 ? 0 : 0xff00) | (v&2 ? 0 : 255);
                break;
            case 0x4c: watchdog = 0; break;
            case 0x4d: irq = false; ++acks; break;
        }
    }
    void frame() { frame([] {}); }
    template<class Hook> void frame(Hook beforeInstruction) {
        if (++watchdog >= 8) {
            ++resets;
            watchdog = 0;
            core.reset(&cpu);
        }
        for (line=0; line<256; ++line) {
            if (!(line&31)) irq = !(line&32);
            target += line<224 ? 80 : 40;
            while (clk.get_cycles()<target) {
                beforeInstruction();
                bool previous = cpu.irq_asserted;
                core.set_irq_level(&cpu,irq);
                // Opcode SYNC qualifies indexed-indirect accesses five cycles later.
                auto start = clk.get_cycles();
                int pc = cpu.pc & 0x7fff;
                if (!previous && pc>=0x5000 && (rom[pc-0x5000]&31)==1)
                    mad = start+5;
                core.execute_next(&cpu);
                if (stall) { clk.incr_cycles(); stall=false; }
                if (clk.get_cycles()==start) throw std::runtime_error("6502 stopped");
            }
            if (line>=25)
                for (int i=0;i<W;++i) pixels[line-25][i]=palette[color(line*256+i)];
        }
    }
};

// Approximate the four POKEY effect channels, sampling registers once per frame.
struct Effects {
    unsigned phase[4]{}, noise = 1, remainder = 0;
    bool high[4]{};
    void queue(SDL_AudioStream* stream, const Byte* regs) {
        if (!stream || SDL_GetAudioStreamQueued(stream)>9600) return;
        float samples[787];
        remainder += 48000*16384;
        int count = remainder/1000000;
        remainder %= 1000000;
        for (int i=0; i<count; ++i) {
            float mix = 0;
            for (int ch=0; ch<4; ++ch) {
                int ctrl = regs[ch*2+1];
                bool fast = (ch==0 && (regs[8]&64)) || (ch==2 && (regs[8]&32));
                unsigned div = fast ? regs[2*ch]+4 : (regs[2*ch]+1)*(regs[8]&1 ? 114 : 28);
                phase[ch] += 1250000;
                while (phase[ch] >= 48000*div) {
                    phase[ch] -= 48000*div;
                    noise = (noise>>1) | (((noise^(noise>>5))&1)<<16);
                    high[ch] = (ctrl&32) ? !high[ch] : (noise&1);
                }
                if (!(ctrl&16)) mix += (high[ch]?1:-1)*(ctrl&15)/120.f;
            }
            samples[i]=mix;
        }
        SDL_PutAudioStreamData(stream,samples,count*sizeof(float));
    }
};

void check(bool ok) {
    if (!ok) throw std::runtime_error(SDL_GetError());
}

void exercise(Board& b, int f) {
    Board::bit(b.in0,5, f<150 || f>=160);
    Board::bit(b.in0,4, f<300 || f>=315);
    if (f>=485 && f<500) { b.x+=2; b.y++; }
    for (int i=0;i<3;i++)
        Board::bit(b.in1,2-i, f<510+i*24 || f>=518+i*24);
}

// Save unscaled arcade palette indices for the native SHR regression test.
// Keep all 231 visible lines so the test checks the crop independently.
void saveIndices(const Board& b, const char* path) {
    std::ofstream out(path, std::ios::binary);
    for (int row = 25; row < 256; ++row)
        for (int x = 0; x < W; ++x)
            out.put(static_cast<char>(b.color(row * W + x)));
    if (!out) throw std::runtime_error(path);
}

int test(Board& b) {
    // Direct writes must alias the same bytes as indexed-indirect pixels.
    for (int row=0; row<32; ++row) {
        for (int col=0; col<256; ++col) {
            int p = 0xe000 + 256*row + col;
            int addr = 0x200 + (row%16)*64 + row/16 + 2*(col/8);
            b.mad = b.clk.get_cycles();
            b.write(p, 0xe0);
            if (b.ram[addr] != (1<<(col%8)) || b.ram[p/4] != (0x11<<(col%4)))
                throw std::runtime_error("Pixel plane alias failed");
            b.write(p, 0);
        }
    }
    b.mad = UINT64_MAX;
    b.stall = false;
    b.plots = 0;
    int x=0,y=0;
    bool ready=false;
    for (int f=0; f<660; ++f) {
        exercise(b,f);
        b.frame([&] {
            if (!ready && b.cpu.pc==0x5b9d && b.ram[0x93]) {
                saveIndices(b,"build/ready.idx");
                ready=true;
            }
        });
        if (f==60) saveIndices(b,"build/title.idx");
        if (f==299 && b.ram[0x66]!=1) throw std::runtime_error("Coin failed");
        if (f==480) { x=b.ram[0xa5]; y=b.ram[0xa6]; }
        if (f==60 || f==570) {
            auto s=SDL_CreateSurfaceFrom(W,H,SDL_PIXELFORMAT_ARGB8888,b.pixels,W*4);
            check(s);
            check(SDL_SavePNG(s,f==60?"build/title.png":"build/play.png"));
            SDL_DestroySurface(s);
        }
    }
    auto r=b.ram;
    printf("660 frames, %d IRQ acks, %d plots, %d resets, aim (%d,%d) -> (%d,%d), ammo %d/%d/%d\n",
           b.acks,b.plots,b.resets,x,y,r[0xa5],r[0xa6],r[0xa0],r[0xa1],r[0xa2]);
    return !ready || b.resets || b.acks<2600 || !b.plots || r[0x66] || !r[0x93] || r[0x91]!=4 ||
           x==r[0xa5] || y==r[0xa6] || r[0xa0]!=9 || r[0xa1]!=9 || r[0xa2]!=9;
}

// Use the same loop boundaries and fire requests as iigs/timing.py.
// Report elapsed pixel clocks, since the CPU slows down for the last 32 rows.
int timing(Board& b) {
    constexpr int count=360, clocks=320*256;
    std::ofstream out("build/arcade-timing.tsv");
    out << "play\tstart_5mhz\twork_5mhz\tinterval_5mhz\texplosions\tammo\tskipped\n";
    int syncs=0, beginSync=0, tick=0, pulse=0, button=0, ammo=0, blasts=0;
    int over=0, lost=0, firstLoss=0, peakTick=0;
    uint64_t start=0, work=0, sum=0, peak=0;
    bool running=false, complete=false;
    for (int f=0; f<1800 && !complete; ++f) {
        if (f<=315) exercise(b,f); // coin and Start only, keep the aim fixed
        b.frame([&] {
            if (complete) return;
            int pc=b.cpu.pc;
            if (pc==0x7b6a) {
                // The IIgs keyboard handler closes each switch for six IRQs.
                b.in1=0x67;
                if (pulse) { Board::bit(b.in1,button,false); --pulse; }
            }
            if (pc==0x7b74) ++syncs;
            if (pc!=0x5017 && pc!=0x501d) return;
            int perLine=b.line<224 ? 80 : 40;
            auto offset=b.clk.get_cycles()-(b.target-perLine);
            uint64_t now=uint64_t(f)*clocks + b.line*320 + offset*(320/perLine);
            if (pc==0x501d) {
                if (running) work=now-start;
                running=false;
                return;
            }
            if (running) return; // IRQ returned to the same instruction
            if (tick) {
                int skipped=syncs-beginSync-1;
                if (!work || skipped<0) throw std::runtime_error("Missing loop boundary");
                out << tick << '\t' << start << '\t' << work << '\t' << now-start
                    << '\t' << blasts << '\t' << ammo << '\t' << skipped << '\n';
                if (work>peak) { peak=work; peakTick=tick; }
                if (work>clocks) ++over;
                if (skipped && !lost) firstLoss=tick;
                lost+=skipped;
                sum+=work;
                if (tick==count) { complete=true; return; }
            }
            if (b.ram[0x91]!=4 || !b.ram[0x93]) {
                if (tick) throw std::runtime_error("Paid play ended early");
                return;
            }
            ++tick;
            start=now;
            beginSync=syncs;
            work=0;
            running=true;
            blasts=b.ram[0x8e];
            ammo=b.ram[0xa0]+b.ram[0xa1]+b.ram[0xa2];
            if (tick>=9 && tick<=241 && (tick-9)%8==0) {
                button=2-((tick-9)/8)%3;
                pulse=6;
            }
        });
    }
    out.close();
    if (!out || !complete || b.resets || ammo>=30)
        throw std::runtime_error("Arcade timing run failed");
    printf("%d play updates in %d refreshes (%.2f/s), %d launches, %.2f ms mean, "
           "%.2f ms peak at %d, %d over budget, %d skipped, first skip at %d\n",
           count,count+lost,5000000.0*count/(clocks*(count+lost)),30-ammo,
           sum/(5000.0*count),peak/5000.0,peakTick,over,lost,firstLoss);
    return 0;
}

int play(Board& b, bool smoke) {
    check(SDL_Init(SDL_INIT_VIDEO));
    SDL_Window* window;
    SDL_Renderer* renderer;
    check(SDL_CreateWindowAndRenderer("Missile Command | 5 coin   1 start   A S D fire   Esc quit",
        W*4,H*4,SDL_WINDOW_RESIZABLE,&window,&renderer));
    check(SDL_SetRenderLogicalPresentation(renderer,W,H,SDL_LOGICAL_PRESENTATION_LETTERBOX));
    auto texture=SDL_CreateTexture(renderer,SDL_PIXELFORMAT_ARGB8888,SDL_TEXTUREACCESS_STREAMING,W,H);
    check(texture);
    check(SDL_SetTextureScaleMode(texture,SDL_SCALEMODE_NEAREST));
    if (!smoke) SDL_SetWindowRelativeMouseMode(window,true);
    SDL_AudioSpec spec{SDL_AUDIO_F32,1,48000};
    auto audio=SDL_InitSubSystem(SDL_INIT_AUDIO) ?
        SDL_OpenAudioDeviceStream(SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK,&spec,nullptr,nullptr) : nullptr;
    if (audio) check(SDL_ResumeAudioStreamDevice(audio));
    else if (smoke) check(false);
    else fprintf(stderr,"Audio unavailable: %s\n",SDL_GetError());
    Effects effects;
    float dx=0,dy=0;
    Uint64 deadline=SDL_GetTicksNS();
    bool quit=false;
    for (int f=0; !quit && (!smoke || f<600); ++f) {
        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type==SDL_EVENT_QUIT) quit=true;
            if (e.type==SDL_EVENT_MOUSE_MOTION) {
                dx+=e.motion.xrel*0.20f;
                dy-=e.motion.yrel*0.20f;
            }
        }
        auto keys=SDL_GetKeyboardState(nullptr);
        if (keys[SDL_SCANCODE_ESCAPE]) break;
        auto mouse=SDL_GetMouseState(nullptr,nullptr);
        Board::bit(b.in0,5,!keys[SDL_SCANCODE_5]);
        Board::bit(b.in0,4,!keys[SDL_SCANCODE_1]);
        Board::bit(b.in0,3,!keys[SDL_SCANCODE_2]);
        for(int i=0;i<3;++i) {
            constexpr int fire[]={SDL_SCANCODE_A,SDL_SCANCODE_S,SDL_SCANCODE_D};
            Board::bit(b.in1,2-i,!keys[fire[i]] && !(mouse&(1<<i)));
        }
        auto move=[](float& delta) {
            int step=std::clamp(int(delta),-6,6);
            delta-=step;
            return step;
        };
        b.x+=move(dx)+3*(keys[SDL_SCANCODE_RIGHT]-keys[SDL_SCANCODE_LEFT]);
        b.y+=move(dy)+3*(keys[SDL_SCANCODE_UP]-keys[SDL_SCANCODE_DOWN]);
        if (smoke) exercise(b,f);
        b.frame();
        effects.queue(audio,b.pokey);
        check(SDL_UpdateTexture(texture,nullptr,b.pixels,W*4));
        check(SDL_RenderClear(renderer));
        check(SDL_RenderTexture(renderer,texture,nullptr,nullptr));
        check(SDL_RenderPresent(renderer));
        if (!smoke) {
            deadline+=16384000;
            auto now=SDL_GetTicksNS();
            if (deadline>now) SDL_DelayPrecise(deadline-now);
            else if (now-deadline>100000000) deadline=now;
        }
    }
    if (audio) SDL_DestroyAudioStream(audio);
    SDL_DestroyTexture(texture);
    SDL_DestroyRenderer(renderer);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return b.resets!=0;
}

int main(int argc,char** argv) try {
    Board b;
    std::string option=argc>1 ? argv[1] : "";
    if (option=="--test") return test(b);
    if (option=="--timing") return timing(b);
    return play(b,option=="--smoke");
} catch (const std::exception& error) {
    fprintf(stderr,"%s\n",error.what());
    SDL_Quit();
    return 1;
}
