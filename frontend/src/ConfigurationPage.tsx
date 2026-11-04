import { useState } from 'react'
import { Cpu, Palette } from 'lucide-react'
import LLMSettingsPage from './LLMSettingsPage'
import ThemeSettingsPage, { type ThemeId } from './ThemeSettingsPage'

export default function ConfigurationPage({ theme, onThemeChange }: { theme: ThemeId; onThemeChange: (theme: ThemeId) => void }) {
  const [section, setSection] = useState<'model' | 'theme'>('model')
  return <>
    <div className="content configuration-tabs-wrap"><div className="configuration-tabs" role="tablist" aria-label="Configuration sections">
      <button role="tab" aria-selected={section === 'model'} className={section === 'model' ? 'active' : ''} onClick={() => setSection('model')}><Cpu size={15} />Model connection</button>
      <button role="tab" aria-selected={section === 'theme'} className={section === 'theme' ? 'active' : ''} onClick={() => setSection('theme')}><Palette size={15} />Theme pattern</button>
    </div></div>
    {section === 'model' ? <LLMSettingsPage /> : <div className="content subpage settings-page"><div className="subpage-head"><div className="eyebrow"><span className="eyebrow-line" />WORKSPACE CONFIGURATION</div><h1>Appearance <em>patterns.</em></h1><p>Choose one of five theme patterns for this workspace.</p></div><ThemeSettingsPage value={theme} onChange={onThemeChange} /></div>}
  </>
}