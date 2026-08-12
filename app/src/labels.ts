/**
 * Display names for motifs.
 *
 * The catalogue keys motifs by a lowercase slug-ish string ("aaron burr sir")
 * that is good for identity and bad for reading. This is the presentation
 * layer for those keys — it lives here rather than in the data so that renaming
 * a label never means re-cutting the bundle.
 *
 * Labels quote the lyric the motif actually sings, punctuated as the show
 * punctuates it. A key with no entry falls back to title case, so a motif added
 * to the catalogue shows up readable straight away and only needs a line here
 * when the default is not good enough.
 */
const LABELS: Record<string, string> = {
  'aaron burr sir': 'Aaron Burr, Sir',
  'aim no higher': 'Aim No Higher',
  'alexander hamilton': 'Alexander Hamilton',
  angelica: 'Angelica',
  'asking me to lead': 'They Are Asking Me to Lead',
  counting: '123456789',
  "doesn't discriminate": "Death Doesn't Discriminate",
  eliza: 'Eliza',
  'equal opposite': 'Equal, Opposite Reaction',
  helpless: 'Helpless',
  'history has its eyes': 'History Has Its Eyes on You',
  'how does a': 'How Does A…',
  'i imagine death': 'I Imagine Death So Much',
  'just you wait': 'Just You Wait',
  'look around': 'Look Around',
  'my shot': 'My Shot',
  'my sister': 'I Know My Sister',
  'on your side': 'Washington on Your Side',
  'phillip rap': "Philip's Rap",
  'quiet uptown': "It's Quiet Uptown",
  'raise a glass': 'Raise a Glass to Freedom',
  'room where it happens': 'The Room Where It Happens',
  'running out of time': 'Running Out of Time',
  satisfied: 'Satisfied',
  'say goodbye': 'Teach Me How to Say Goodbye',
  'schuyler sisters': 'The Schuyler Sisters',
  'story of tonight': 'The Story of Tonight',
  'summer in the city': 'Summer in the City',
  'talk less': 'Talk Less, Smile More',
  'that would be enough': 'That Would Be Enough',
  'that would be enough B': 'That Would Be Enough (B)',
  'wait for it': 'Wait for It',
  // The catalogue key quotes Dear Theodosia, but the return in It's Quiet
  // Uptown drops those words and keeps these — the only phrase all three share.
  'when you smile': 'I Fall Apart',
  'who tells your story': 'Who Tells Your Story',
  "you'll be back": "You'll Be Back",
}

// Words a title keeps lowercase unless they open it.
const MINOR = new Set([
  'a', 'an', 'and', 'as', 'at', 'but', 'by', 'for', 'from', 'in', 'nor', 'of',
  'on', 'or', 'so', 'the', 'to', 'up', 'yet',
])

function titleCase(name: string): string {
  return name
    .split(/\s+/)
    .map((w, i) => (i > 0 && MINOR.has(w) ? w : w.charAt(0).toUpperCase() + w.slice(1)))
    .join(' ')
}

export function motifLabel(name: string): string {
  return LABELS[name] ?? titleCase(name)
}
