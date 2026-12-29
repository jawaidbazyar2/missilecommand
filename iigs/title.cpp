// Compile the restored marquee into a flat IIgs 320-mode SHR screen.
// The game only has to install the pixels, SCBs and palettes at startup.
#include <png.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <fstream>
#include <limits>
#include <numbers>
#include <set>
#include <span>
#include <stdexcept>
#include <string_view>
#include <vector>

namespace {
constexpr int W = 320, H = 200, artHeight = 140, artPalettes = 15;
using Byte = uint8_t;
using Color = std::array<int, 3>;
using Palette = std::array<Color, 16>;
using Artwork = std::array<std::array<Color, W>, artHeight>;
std::array<Palette, 16> palettes;
std::array<Byte, 32768> screen; // Pixels, 256 SCBs (200 active), 256 RGB words

// Calibrate the VGC inks against flat areas of the supplied photograph.
// The cleaned artwork's orange is near (252,90,1), the panel near
// (255,130,0). Magenta and navy need smaller shifts. Weight by chroma
// so antialiased edges follow their ink and neutrals remain neutral.
Color panelInk(Color c) {
    auto [r, g, b] = c;
    double orange = std::clamp(std::min((r-g)/155., (g-b)/80.), 0., 1.);
    double pink = std::clamp(std::min((r-g)/190., (b-g)/114.), 0., 1.);
    double navy = std::clamp(std::min({(b-r)/100., (b-g)/80., (88-g)/64.}), 0., 1.);
    return {std::min(255, r + int(std::round(4*pink + 3*orange))),
            g + int(std::round(42*orange)),
            std::clamp(b + int(std::round(23*pink - 21*navy)), 0, 255)};
}

// Scale in one pass with a separable Lanczos filter. Preserve fine black
// outlines without using a noisy dither in the flat screen-printed colors.
using Taps = std::vector<std::pair<int, double>>;
Taps taps(int index, int source, int dest) {
    double step = double(source) / dest, center = (index + .5) * step - .5;
    Taps result;
    double sum = 0;
    for (int i = std::max(0, int(std::ceil(center - 3 * step)));
         i < source && i < center + 3 * step; ++i) {
        double t = std::numbers::pi * (i - center) / step;
        double weight = t == 0 ? 1.0 : 3 * std::sin(t) * std::sin(t / 3) / (t * t);
        result.emplace_back(i, weight);
        sum += weight;
    }
    for (auto &[i, weight] : result) weight /= sum;
    return result;
}

Artwork sample(const char *path) {
    png_image image{};
    image.version = PNG_IMAGE_VERSION;
    if (!png_image_begin_read_from_file(&image, path)) throw std::runtime_error(image.message);
    image.format = PNG_FORMAT_RGB;
    std::vector<Byte> raw(PNG_IMAGE_SIZE(image));
    if (!png_image_finish_read(&image, nullptr, raw.data(), 0, nullptr))
        throw std::runtime_error(image.message);
    if (std::abs(double(image.width) / image.height - double(W) / artHeight) > .02)
        throw std::runtime_error("Expected a rectified 2.28:1 marquee");
    std::array<Taps, W> columns;
    for (int x = 0; x < W; ++x) columns[x] = taps(x, image.width, W);
    Artwork art;
    for (int y = 0; y < artHeight; ++y) {
        auto rows = taps(y, image.height, artHeight);
        for (int x = 0; x < W; ++x) {
            double rgb[3]{};
            for (auto [row, wy] : rows)
                for (auto [col, wx] : columns[x]) {
                    auto p = &raw[(row * image.width + col) * 3];
                    for (int i = 0; i < 3; ++i) rgb[i] += p[i] * (wx * wy);
                }
            for (int i = 0; i < 3; ++i)
                art[y][x][i] = std::clamp(int(std::round(rgb[i])), 0, 255);
            art[y][x] = panelInk(art[y][x]);
        }
    }
    return art;
}

Color rgb(int word) {
    return {17 * ((word >> 8) & 15), 17 * ((word >> 4) & 15), 17 * (word & 15)};
}

int word(Color c) {
    return (c[0] / 17) * 256 + (c[1] / 17) * 16 + c[2] / 17;
}

int distance(Color a, Color b) {
    int r = a[0] - b[0], g = a[1] - b[1], v = a[2] - b[2];
    return 3 * r * r + 5 * g * g + 2 * v * v;
}

int nearest(Color pixel, const Palette &pal, int n = 16) {
    int best = 0;
    for (int j = 1; j < n; ++j)
        if (distance(pixel, pal[j]) < distance(pixel, pal[best])) best = j;
    return best;
}

// Split the most expensive cluster first, then refine directly in the
// VGC's 12-bit color space. No assumptions about which lines share inks.
Palette fit(std::span<const Color> pixels) {
    Palette pal{};
    for (int n = 1; n <= 16; ++n) {
        int split = 0;
        Color next{};
        for (int pass = 0; pass < 8; ++pass) {
            int count[16]{}, farthest[16]{};
            int64_t error[16]{};
            Color sum[16]{}, farColor[16]{};
            for (Color c : pixels) {
                int k = nearest(c, pal, n);
                ++count[k];
                for (int b = 0; b < 3; ++b) sum[k][b] += c[b];
                int d = distance(c, pal[k]);
                error[k] += d;
                if (d > farthest[k]) {
                    farthest[k] = d;
                    farColor[k] = c;
                }
            }
            Palette old = pal;
            split = 0;
            for (int k = 0; k < n; ++k) {
                if (!count[k]) continue;
                if (error[k] > error[split]) split = k;
                for (int b = 0; b < 3; ++b)
                    pal[k][b] = 17 * int(std::round(double(sum[k][b]) / (count[k] * 17)));
            }
            next = farColor[split];
            if (old == pal) break;
        }
        if (n < 16) pal[n] = next;
    }
    return pal;
}

int64_t cost(std::span<const Color> pixels, const Palette &pal) {
    int64_t total = 0;
    for (Color c : pixels) total += distance(c, pal[nearest(c, pal)]);
    return total;
}

void pixel(int x, int y, int ink) {
    Byte &b = screen.at(y * W / 2 + x / 2);
    b = x & 1 ? (b & 0xf0) | ink : (b & 0x0f) | ink << 4;
}

void marquee(const Artwork &art) {
    // Start with contiguous bands. Alternate fitting the palettes and
    // choosing the lowest-error palette for each individual scan line.
    Byte *scb = &screen[0x7d00];
    std::array<int64_t, artHeight> errors{};
    for (int y = 0; y < artHeight; ++y) scb[y] = y * artPalettes / artHeight;
    for (int pass = 0; pass < 8; ++pass) {
        std::vector<Color> groups[artPalettes];
        for (int y = 0; y < artHeight; ++y) {
            auto &group = groups[scb[y]];
            group.insert(group.end(), art[y].begin(), art[y].end());
        }
        bool changed = false;
        for (int p = 0; p < artPalettes; ++p) {
            auto &group = groups[p];
            if (group.empty()) {
                // Give a freed palette to the least accurate remaining row.
                auto worst = std::max_element(errors.begin(), errors.end());
                palettes[p] = fit(art[worst - errors.begin()]);
                *worst = 0;
            } else {
                Palette fresh = fit(group);
                if (!pass || cost(group, fresh) < cost(group, palettes[p])) palettes[p] = fresh;
            }
        }
        for (int y = 0; y < artHeight; ++y) {
            errors[y] = std::numeric_limits<int64_t>::max();
            int choice = 0;
            for (int p = 0; p < artPalettes; ++p) {
                auto error = cost(art[y], palettes[p]);
                if (error < errors[y]) {
                    errors[y] = error;
                    choice = p;
                }
            }
            changed |= scb[y] != choice;
            scb[y] = choice;
        }
        if (!changed) break;
    }
    for (int y = 0; y < artHeight; ++y)
        for (int x = 0; x < W; ++x) pixel(x, y, nearest(art[y][x], palettes[scb[y]]));
}

// Five pixels per letter leaves room for three columns of controls at 1:1.
void text(int x, int y, std::string_view str, int ink) {
    constexpr std::string_view alphabet = " 125+ABCDEFGHIJKLMNOPQRSTUVWXYZ";
    constexpr Byte font[][7] = {
        {}, {4,12,4,4,4,4,14}, {14,17,1,2,4,8,31}, {31,16,16,30,1,1,30},
        {0,4,4,31,4,4,0},
        {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {14,17,16,16,16,17,14},
        {30,17,17,17,17,17,30}, {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16},
        {14,17,16,23,17,17,14}, {17,17,17,31,17,17,17}, {31,4,4,4,4,4,31},
        {7,2,2,2,2,18,12}, {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31},
        {17,27,21,21,17,17,17}, {17,25,21,19,17,17,17}, {14,17,17,17,17,17,14},
        {30,17,17,30,16,16,16}, {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17},
        {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {17,17,17,17,17,17,14},
        {17,17,17,17,17,10,4}, {17,17,17,21,21,27,17}, {17,17,10,4,10,17,17},
        {17,17,10,4,4,4,4}, {31,1,2,4,8,16,31}
    };
    static_assert(std::size(font) == alphabet.size());
    for (char ch : str) {
        auto k = alphabet.find(ch);
        if (k == std::string_view::npos || x + 5 > W) throw std::runtime_error("Bad caption");
        for (int r = 0; r < 7; ++r)
            for (int i = 0; i < 5; ++i)
                if (font[k][r] & (16 >> i)) pixel(x + i, y + r, ink);
        x += 6;
    }
}

void rect(int x, int y, int w, int h, int ink) {
    for (int j = y; j < y + h; ++j)
        for (int i = x; i < x + w; ++i) pixel(i, j, ink);
}

void controls() {
    constexpr int inks[] = {0x012, 0xffe, 0xff7, 0xf80, 0x7df, 0x169, 0x024, 0x148};
    for (size_t i = 0; i < std::size(inks); ++i) palettes[15][i] = rgb(inks[i]);
    std::fill_n(&screen[0x7d00 + artHeight], H - artHeight, 15);
    auto action = [](int x, int top, std::string_view key, std::string_view label, int ink) {
        rect(x+1, top+2, 13, 12, ink+1);
        rect(x, top+2, 15, 10, ink+1);
        rect(x, top+1, 15, 10, ink);
        rect(x+1, top, 13, 12, ink);
        rect(x+2, top, 11, 1, 1);
        text(x+5, top+2, key, 0);
        text(x+21, top+3, label, 1);
    };
    action( 12, 145, "5", "INSERT COIN", 2);
    action(117, 145, "1", "ONE PLAYER", 2);
    action(221, 145, "2", "TWO PLAYERS", 2);
    action( 12, 162, "A", "FIRE LEFT", 4);
    action(117, 162, "S", "FIRE CENTER", 4);
    action(221, 162, "D", "FIRE RIGHT", 4);

    rect(0, 180, W, 1, 7);
    rect(0, 181, W, 19, 6);
    text(12, 187, "AIM", 2);
    text(39, 187, "MOUSE OR ARROWS", 1);
    rect(157, 185, 1, 11, 7);
    text(185, 187, "QUIT", 2);
    text(218, 187, "OPEN APPLE + Q", 1);
}

void save(const char *rawPath, const char *previewPath) {
    for (int i = 0; i < 256; ++i) {
        int color = word(palettes[i/16][i%16]);
        screen[0x7e00 + i*2] = color & 255;
        screen[0x7e01 + i*2] = color >> 8;
    }
    std::ofstream file;
    file.exceptions(std::ios::badbit | std::ios::failbit);
    file.open(rawPath, std::ios::binary);
    file.write(reinterpret_cast<const char *>(screen.data()), screen.size());
    file.close();

    // Decode the actual packed result for a nearest-neighbor 2x proof.
    std::set<int> used, lines;
    std::vector<Byte> pixels(W * H * 4 * 3);
    for (int y = 0; y < H*2; ++y) {
        int pal = screen[0x7d00 + y/2];
        lines.insert(pal);
        for (int x = 0; x < W*2; ++x) {
            int packed = screen[y/2 * (W/2) + x/4];
            int idx = (x & 2) ? packed & 15 : packed >> 4;
            int off = 0x7e00 + pal*32 + idx*2;
            int code = screen[off] + screen[off+1]*256;
            used.insert(code);
            Color c = rgb(code);
            std::copy(c.begin(), c.end(), pixels.begin() + 3 * (y * W*2 + x));
        }
    }
    png_image preview{};
    preview.version = PNG_IMAGE_VERSION;
    preview.width = W*2;
    preview.height = H*2;
    preview.format = PNG_FORMAT_RGB;
    if (!png_image_write_to_file(&preview, previewPath, 0, pixels.data(), 0, nullptr))
        throw std::runtime_error(preview.message);
    std::printf("320x200 title: %zu visible colors in %zu SHR palettes\n", used.size(), lines.size());
}
} // namespace

int main(int argc, char **argv) try {
    if (argc != 4) throw std::runtime_error("Usage: title marquee.png card.shr preview.png");
    marquee(sample(argv[1]));
    controls();
    save(argv[2], argv[3]);
    return 0;
} catch (const std::exception &e) {
    std::fprintf(stderr, "title: %s\n", e.what());
    return 1;
}
