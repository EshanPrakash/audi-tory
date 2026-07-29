import { useState, useRef, useEffect } from 'react'
import './App.css'

// config
const API_URL = import.meta.env.VITE_API_URL
const MAX_TEXT_CHARS = 50_000
const PLAYBACK_SPEEDS = [0.75, 1, 1.25, 1.5, 2]

// short example notes so first-time users can see what good input looks like
const EXAMPLE_NOTES = {
  Photosynthesis: `Photosynthesis is the process by which plants convert sunlight into energy.
Chlorophyll is the pigment inside plant cells that absorbs light — mostly red and blue wavelengths, reflecting green, which is why plants look green.
This absorbed light energy drives a two-stage process: the light-dependent reactions and the Calvin cycle.
In the light-dependent reactions, water molecules are split, releasing oxygen as a byproduct — this is where all atmospheric oxygen comes from.
The energy captured is stored as ATP and NADPH, which then power the Calvin cycle.
In the Calvin cycle, CO2 from the air is fixed into glucose using that stored energy.`,
  'Black Holes': `Black holes form when massive stars — typically more than 20 times the mass of the Sun — exhaust their nuclear fuel and collapse under their own gravity.
The core collapses so densely that it creates a singularity, a point where known physics breaks down.
Surrounding the singularity is the event horizon — the boundary beyond which escape velocity exceeds the speed of light, making it a point of no return.
Black holes are detected indirectly: through gravitational effects on nearby stars, X-ray emissions from accretion disks, and gravitational waves from mergers.`,
  Stoicism: `Stoicism is a philosophy founded in Athens around 300 BC by Zeno of Citium, later developed by Epictetus, Seneca, and Roman Emperor Marcus Aurelius.
The central practice is the dichotomy of control: clearly distinguishing what is up to you (your thoughts, values, actions) from what is not (external outcomes, other people, circumstances).
You focus only on the former and accept the latter with equanimity.
Virtue — wisdom, courage, justice, temperance — is the only true good. Everything else (wealth, health, reputation) is a "preferred indifferent": nice to have, but not necessary for a good life.`,
}

// word count + guidance shown under the length selector
const LENGTH_INFO = {
  short: { words: '~200 words', hint: 'Quick review — good for notes that are already short or dense.' },
  medium: { words: '~800 words', hint: 'Standard study session — good for a few pages of notes.' },
  long: { words: '~1800 words', hint: 'Deep dive — best for longer or sparse notes that need more elaboration.' },
}

// rough word count below/above which a length setting is likely to under- or over-shoot the notes
const SHORT_NOTES_WORDS = 60
const LONG_NOTES_WORDS = 900

// available Polly neural voices
const VOICES = [
  { id: 'Matthew', label: 'Matthew (Masculine)' },
  { id: 'Joanna', label: 'Joanna (Feminine)' },
  { id: 'Ruth', label: 'Ruth (Feminine)' },
  { id: 'Stephen', label: 'Stephen (Masculine)' },
]

// converts a file object to a base64 string for the API
function toBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result.split(',')[1])
    reader.onerror = reject
    reader.readAsDataURL(file)
  })
}

export default function App() {
  const [mode, setMode] = useState('pdf')
  const [pdf, setPdf] = useState(null)
  const [notes, setNotes] = useState('')
  const [style, setStyle] = useState('concepts')
  const [length, setLength] = useState('short')
  const [voice, setVoice] = useState('Matthew')
  const [loading, setLoading] = useState(false)
  const [downloadUrl, setDownloadUrl] = useState(null)
  const [error, setError] = useState(null)
  const [playbackRate, setPlaybackRate] = useState(1)
  const audioRef = useRef(null)

  useEffect(() => {
    if (audioRef.current) audioRef.current.playbackRate = playbackRate
  }, [playbackRate, downloadUrl])

  // clears results and errors when switching between pdf and text mode
  const handleModeSwitch = (newMode) => {
    setMode(newMode)
    setDownloadUrl(null)
    setError(null)
  }

  // loads a sample note into the text box so first-time users can see what good input looks like
  const loadExample = (key) => {
    setMode('text')
    setNotes(EXAMPLE_NOTES[key].trim())
    setDownloadUrl(null)
    setError(null)
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true)
    setError(null)
    setDownloadUrl(null)

    try {
      let body

      if (mode === 'pdf') {
        if (!pdf) throw new Error('Please select a PDF.')
        if (pdf.size > 5 * 1024 * 1024) throw new Error('PDF must be under 5MB.')
        const base64 = await toBase64(pdf)
        body = { pdf: base64, style, length, voice }
      } else {
        if (!notes.trim()) throw new Error('Please paste some notes.')
        if (notes.length > MAX_TEXT_CHARS) throw new Error(`Notes must be under ${MAX_TEXT_CHARS.toLocaleString()} characters.`)
        body = { notes, style, length, voice }
      }

      const res = await fetch(API_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || 'Something went wrong.')
      setDownloadUrl(data.url)
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  // disable submit if loading or if the active input is empty
  const canSubmit = !loading && (mode === 'pdf' ? !!pdf : !!notes.trim())

  // rough heads-up when the selected length seems mismatched with the pasted notes' size
  const notesWordCount = mode === 'text' ? notes.trim().split(/\s+/).filter(Boolean).length : 0
  let lengthWarning = null
  if (mode === 'text' && notesWordCount > 0) {
    if (length === 'long' && notesWordCount < SHORT_NOTES_WORDS) {
      lengthWarning = 'Your notes are quite short for Long — the model may pad rather than add real depth. Consider Short or Medium.'
    } else if (length === 'short' && notesWordCount > LONG_NOTES_WORDS) {
      lengthWarning = 'Your notes are lengthy for Short — a lot will get cut. Consider Medium or Long to keep more detail.'
    }
  }

  return (
    <div className="container">
      <h1>audi-tory</h1>
      <p className="subtitle">
        Turn your notes into a narrated audio explanation. Upload a PDF or paste text,
        pick a style and voice, and get an MP3 back in seconds.
      </p>

      <details className="about">
        <summary>How it works</summary>
        <p>
          audi-tory sends your notes to an AI model to write a spoken-word script in the
          style and length you pick, then converts that script to an MP3 with a neural
          voice. Plain text works best — a few short paragraphs of real notes, not just a
          topic name. Not sure what to try? Load an example below.
        </p>
      </details>

      <div className="example-notes">
        <span>Try an example:</span>
        {Object.keys(EXAMPLE_NOTES).map((key) => (
          <button key={key} type="button" onClick={() => loadExample(key)}>
            {key}
          </button>
        ))}
      </div>

      <div className="mode-toggle">
        <button
          type="button"
          className={mode === 'pdf' ? 'active' : ''}
          onClick={() => handleModeSwitch('pdf')}
        >
          PDF Upload
        </button>
        <button
          type="button"
          className={mode === 'text' ? 'active' : ''}
          onClick={() => handleModeSwitch('text')}
        >
          Paste Text
        </button>
      </div>

      <form onSubmit={handleSubmit}>
        {mode === 'pdf' ? (
          <div className="field">
            <label>PDF Notes</label>
            <input
              type="file"
              accept="application/pdf"
              onChange={(e) => { setPdf(e.target.files[0]); setDownloadUrl(null) }}
            />
          </div>
        ) : (
          <div className="field">
            <label>Notes <span className="char-count">{notes.length.toLocaleString()} / {MAX_TEXT_CHARS.toLocaleString()}</span></label>
            <textarea
              value={notes}
              onChange={(e) => { setNotes(e.target.value); setDownloadUrl(null) }}
              placeholder="Paste your notes here..."
              rows={8}
            />
          </div>
        )}

        <div className="field">
          <label>Style</label>
          <select value={style} onChange={(e) => setStyle(e.target.value)}>
            <option value="concepts">Core Concepts</option>
            <option value="podcast">Podcast</option>
            <option value="readback">Readback</option>
          </select>
        </div>

        <div className="field">
          <label>Length</label>
          <select value={length} onChange={(e) => setLength(e.target.value)}>
            <option value="short">Short (~200 words)</option>
            <option value="medium">Medium (~800 words)</option>
            <option value="long">Long (~1800 words)</option>
          </select>
          <p className="field-hint">{LENGTH_INFO[length].words} — {LENGTH_INFO[length].hint}</p>
          {lengthWarning && <p className="field-warning">{lengthWarning}</p>}
        </div>

        <div className="field">
          <label>Voice</label>
          <select value={voice} onChange={(e) => setVoice(e.target.value)}>
            {VOICES.map((v) => (
              <option key={v.id} value={v.id}>{v.label}</option>
            ))}
          </select>
        </div>

        <button type="submit" disabled={!canSubmit}>
          {loading ? 'Generating audio...' : 'Generate Audio'}
        </button>
        {loading && <p className="loading-hint">This can take 20–30 seconds. Hang tight.</p>}
      </form>

      {error && <p className="error">{error}</p>}

      {downloadUrl && (
        <div className="result">
          <p>Your audio is ready.</p>
          <audio ref={audioRef} controls src={downloadUrl} className="audio-player" />
          <div className="speed-control">
            <label htmlFor="speed">Speed</label>
            <select
              id="speed"
              value={playbackRate}
              onChange={(e) => setPlaybackRate(Number(e.target.value))}
            >
              {PLAYBACK_SPEEDS.map((speed) => (
                <option key={speed} value={speed}>{speed}x</option>
              ))}
            </select>
          </div>
          <a href={downloadUrl} target="_blank" rel="noopener noreferrer">Download MP3</a>
        </div>
      )}
    </div>
  )
}
