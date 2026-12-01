// Puzzle locks (journal-handwritten-web #53): open an extra sealed by tools/book_cipher.py lock.
//
// The answer to a puzzle is the key, so nothing readable sits in the page source: the extra is
// AES-256-GCM ciphertext under a key derived from the normalised answer with PBKDF2-HMAC-SHA256.
// A wrong answer fails the GCM tag and returns null. There is no timer and no hint here: whether
// a lock ever opens without its answer is the author's decision.
//
// normalizeAnswer() must stay identical to norm_answer() in tools/book_cipher.py;
// tests/test_puzzle_lock.mjs opens an envelope the Python tool sealed.

const APOS = /['’‘ʼ]/gu;
const NOT_WORD = /[^\p{L}\p{N}]+/gu;

export function normalizeAnswer(answer) {
  return String(answer).normalize('NFKC').toLowerCase().replace(APOS, '')
    .replace(NOT_WORD, ' ').trim();
}

function bytes(b64) {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

export function isLock(envelope) {
  return !!envelope && envelope.v === 1 && envelope.kdf === 'PBKDF2-SHA256' && envelope.aead === 'AES-256-GCM'
    && Number.isInteger(envelope.iter) && envelope.iter >= 100000
    && ['salt', 'iv', 'ct'].every(k => typeof envelope[k] === 'string');
}

// Resolves to the sealed bytes (Uint8Array), or null when the answer does not open the lock.
export async function unlock(envelope, answer, subtle = globalThis.crypto.subtle) {
  if (!isLock(envelope)) throw new Error('not a version-1 lock');
  const word = normalizeAnswer(answer);
  if (!word) return null;
  const base = await subtle.importKey('raw', new TextEncoder().encode(word), 'PBKDF2', false, ['deriveKey']);
  const key = await subtle.deriveKey(
    { name: 'PBKDF2', hash: 'SHA-256', salt: bytes(envelope.salt), iterations: envelope.iter },
    base, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
  try {
    const plain = await subtle.decrypt(
      { name: 'AES-GCM', iv: bytes(envelope.iv), additionalData: new TextEncoder().encode(envelope.aad || 'vf-lock-1') },
      key, bytes(envelope.ct));
    return new Uint8Array(plain);
  } catch {
    return null;
  }
}

export async function unlockText(envelope, answer, subtle) {
  const out = await unlock(envelope, answer, subtle);
  return out === null ? null : new TextDecoder().decode(out);
}
