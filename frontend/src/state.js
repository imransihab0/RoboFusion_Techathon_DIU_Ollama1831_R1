// Visual mapping for zone states. Every state pairs a COLOR with a distinct
// ICON and a text LABEL so the dashboard never relies on colour alone
// (accessibility — Test Case 16b).
export const STATE_META = {
  SAFE:     { color: '#1f9d55', icon: '✓', label: 'SAFE' },
  WARNING:  { color: '#d99e00', icon: '▲', label: 'WARNING' },
  CRITICAL: { color: '#d23b3b', icon: '⏻', label: 'CRITICAL' },
  OFFLINE:  { color: '#6b7280', icon: '⚡', label: 'OFFLINE' },
}

export const HAZARD_ICON = {
  fire: '🔥', gas: '☁️', water: '💧', occupancy: '🚶', manual: '🛠️',
}

export function meta(state) {
  return STATE_META[state] || STATE_META.OFFLINE
}
