// O sensei: um shiba de faixa na cabeça. A boca acompanha a voz do tutor; os olhos, o humor.
// SVG desenhado aqui mesmo (sem imagem externa); a boca é movida por requestAnimationFrame.

export type Mood = "idle" | "talk" | "listen" | "think" | "happy" | "oops" | "sleep";

const SVG = `
<svg viewBox="0 0 240 240" class="sensei-svg" aria-hidden="true">
  <defs>
    <radialGradient id="fur" cx="50%" cy="38%" r="70%">
      <stop offset="0" stop-color="#F6B26B"/><stop offset="1" stop-color="#DE7B2E"/>
    </radialGradient>
    <clipPath id="mouth-clip"><ellipse class="m-clip" cx="120" cy="147" rx="11" ry="1"/></clipPath>
  </defs>
  <ellipse cx="120" cy="230" rx="62" ry="7" fill="#000" opacity=".12"/>
  <g class="s-body">
    <path d="M62 240 Q66 186 120 180 Q174 186 178 240 Z" fill="#33406A"/>
    <path d="M100 182 L120 214 L140 182 Q130 178 120 178 Q110 178 100 182 Z" fill="#FFF6E8"/>
    <path d="M104 181 L120 207 L136 181" fill="none" stroke="#C9473A" stroke-width="4" stroke-linejoin="round"/>
  </g>
  <g class="s-head">
    <g class="s-ear s-ear-l"><path d="M50 98 L58 26 Q72 26 106 64 Z" fill="url(#fur)"/>
      <path d="M60 86 L64 40 Q74 42 94 66 Z" fill="#F7CBA6"/></g>
    <g class="s-ear s-ear-r"><path d="M190 98 L182 26 Q168 26 134 64 Z" fill="url(#fur)"/>
      <path d="M180 86 L176 40 Q166 42 146 66 Z" fill="#F7CBA6"/></g>
    <ellipse cx="120" cy="114" rx="80" ry="68" fill="url(#fur)"/>
    <path d="M48 118 Q56 178 120 184 Q184 178 192 118 Q166 142 120 132 Q74 142 48 118 Z" fill="#FFF1DC"/>
    <ellipse cx="88" cy="86" rx="8" ry="4.5" fill="#FFF1DC"/>
    <ellipse cx="152" cy="86" rx="8" ry="4.5" fill="#FFF1DC"/>
    <path d="M42 82 Q120 46 198 82 L196 98 Q120 64 44 98 Z" fill="#FFFDF8"/>
    <circle cx="120" cy="68" r="8.5" fill="#D94B3B"/>
    <path d="M194 86 Q212 80 222 92 Q208 94 200 98 Z M196 94 Q210 102 214 118 Q202 110 194 102 Z" fill="#FFFDF8"/>
    <g class="eyes-open">
      <g class="eye"><ellipse cx="90" cy="110" rx="7.5" ry="9" fill="#2A1E17"/><circle class="glint" cx="92.6" cy="106.5" r="2.6" fill="#fff"/></g>
      <g class="eye"><ellipse cx="150" cy="110" rx="7.5" ry="9" fill="#2A1E17"/><circle class="glint" cx="152.6" cy="106.5" r="2.6" fill="#fff"/></g>
    </g>
    <g class="eyes-happy" fill="none" stroke="#2A1E17" stroke-width="4.5" stroke-linecap="round">
      <path d="M81 113 Q90 101 99 113"/><path d="M141 113 Q150 101 159 113"/>
    </g>
    <g class="eyes-closed" fill="none" stroke="#2A1E17" stroke-width="4" stroke-linecap="round">
      <path d="M82 111 Q90 116 98 111"/><path d="M142 111 Q150 116 158 111"/>
    </g>
    <ellipse class="blush" cx="72" cy="136" rx="11" ry="6.5" fill="#F28B82"/>
    <ellipse class="blush" cx="168" cy="136" rx="11" ry="6.5" fill="#F28B82"/>
    <path d="M110 128 Q120 121 130 128 Q127 137 120 138 Q113 137 110 128 Z" fill="#2A1E17"/>
    <g class="mouth-open">
      <ellipse class="m-hole" cx="120" cy="147" rx="11" ry="1" fill="#7A2B2B"/>
      <ellipse class="m-tongue" cx="120" cy="156" rx="7" ry="5" fill="#F08A8A" clip-path="url(#mouth-clip)"/>
    </g>
    <path d="M107 141 Q113 148 120 141 Q127 148 133 141" fill="none" stroke="#2A1E17" stroke-width="3" stroke-linecap="round"/>
    <path class="sweat" d="M200 104 Q206 116 200 122 Q193 116 200 104 Z" fill="#8FC7F2"/>
  </g>
  <g class="zzz" fill="#7C86A8" font-weight="800" font-family="ui-rounded, system-ui, sans-serif">
    <text x="186" y="52" font-size="22">z</text><text x="202" y="34" font-size="16">z</text><text x="214" y="20" font-size="12">z</text>
  </g>
</svg>`;

let count = 0;

export class Sensei {
  private root: SVGSVGElement;
  private hole: SVGEllipseElement;
  private clip: SVGEllipseElement;
  private tongue: SVGEllipseElement;
  private talking = false;
  private open = 0;
  private target = 0;
  private nextSyllable = 0;
  private raf = 0;

  constructor(host: HTMLElement) {
    // ids únicos: vários sensei na mesma página (gradiente de um escondido não pinta o outro)
    const n = ++count;
    host.innerHTML = SVG.replace(/id="(fur|mouth-clip)"/g, `id="$1-${n}"`).replace(/url\(#(fur|mouth-clip)\)/g, `url(#$1-${n})`);
    this.root = host.querySelector("svg")!;
    this.hole = this.root.querySelector(".m-hole")!;
    this.clip = this.root.querySelector(".m-clip")!;
    this.tongue = this.root.querySelector(".m-tongue")!;
    this.mood("idle");
  }

  mood(m: Mood) {
    this.root.setAttribute("class", `sensei-svg mood-${m}`);
  }

  /** Liga e desliga o movimento da boca (só enquanto o áudio do tutor está tocando de verdade). */
  talk(on: boolean) {
    if (on === this.talking) return;
    this.talking = on;
    if (!this.raf) this.raf = requestAnimationFrame((t) => this.frame(t));
  }

  private frame(t: number) {
    if (this.talking) {
      // sílabas falsas: ~5 por segundo, abertura e duração variando um pouco
      if (t >= this.nextSyllable) {
        const closing = this.target > 0.15;
        this.target = closing ? Math.random() * 0.12 : 0.35 + Math.random() * 0.65;
        this.nextSyllable = t + (closing ? 50 + Math.random() * 70 : 90 + Math.random() * 110);
      }
    } else {
      this.target = 0;
    }
    this.open += (this.target - this.open) * 0.45;
    const ry = 1 + this.open * 11;
    this.hole.setAttribute("ry", ry.toFixed(2));
    this.clip.setAttribute("ry", ry.toFixed(2));
    this.hole.setAttribute("cy", (144 + ry * 0.6).toFixed(2));
    this.clip.setAttribute("cy", (144 + ry * 0.6).toFixed(2));
    this.tongue.setAttribute("cy", (146 + ry * 1.25).toFixed(2));
    if (this.talking || this.open > 0.01) this.raf = requestAnimationFrame((x) => this.frame(x));
    else {
      this.raf = 0;
      this.open = 0;
    }
  }
}
