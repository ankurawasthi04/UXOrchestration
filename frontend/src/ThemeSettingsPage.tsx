import { Check, Moon, Palette, ShieldCheck, Sun } from 'lucide-react'

export type ThemeId = 'enterprise' | 'blue-enterprise' | 'soft-minimal' | 'agentic' | 'dark-enterprise'

const patterns: { id: ThemeId; number: string; name: string; description: string; colors: string[]; icon: typeof Sun }[] = [
  { id: 'enterprise', number: '01', name: 'Light Enterprise', description: 'Balanced surfaces and restrained brand blue.', colors: ['#F0F0F0', '#FFFFFF', '#15496D', '#2B628C'], icon: Sun },
  { id: 'blue-enterprise', number: '02', name: 'Blue Enterprise', description: 'Stronger blue emphasis for corporate dashboards.', colors: ['#F0F0F0', '#FFFFFF', '#15496D', '#2B628C'], icon: ShieldCheck },
  { id: 'soft-minimal', number: '03', name: 'Soft Minimal', description: 'Quiet surfaces with a light, low-chrome sidebar.', colors: ['#F0F0F0', '#FFFFFF', '#E1E2DF', '#15496D'], icon: Palette },
  { id: 'agentic', number: '04', name: 'Hybrid Agentic AI', description: 'Enterprise blue with distinct AI state colors.', colors: ['#F0F0F0', '#FFFFFF', '#15496D', '#10B981'], icon: Palette },
  { id: 'dark-enterprise', number: '05', name: 'Dark Enterprise', description: 'Deep blue-gray surfaces for low-light work.', colors: ['#243746', '#2D4352', '#2B628C', '#9DC6E0'], icon: Moon },
]

export default function ThemeSettingsPage({ value, onChange }: { value: ThemeId; onChange: (theme: ThemeId) => void }) {
  return <section className="theme-settings">
    <div className="theme-intro"><span className="section-kicker">THEME PATTERN</span><h2>Choose your workspace palette</h2><p>Applies immediately and is saved for this browser.</p></div>
    <div className="theme-grid" role="radiogroup" aria-label="Theme pattern">
      {patterns.map((pattern) => {
        const Icon = pattern.icon
        const selected = value === pattern.id
        return <button key={pattern.id} className={`theme-option ${selected ? 'selected' : ''}`} role="radio" aria-checked={selected} onClick={() => onChange(pattern.id)}>
          <div className={`theme-preview preview-${pattern.id}`}><div className="preview-sidebar"><i /><i /><i /></div><div className="preview-page"><span /><div><i /><i /></div><b /></div></div>
          <div className="theme-option-detail"><span className="theme-index">PATTERN {pattern.number}</span><span className="theme-option-title"><Icon size={14} />{pattern.name}{selected && <Check size={14} className="theme-check" />}</span><span className="theme-description">{pattern.description}</span><span className="theme-swatches">{pattern.colors.map((color, index) => <i key={`${color}-${index}`} style={{ background: color }} />)}</span></div>
        </button>
      })}
    </div>
  </section>
}