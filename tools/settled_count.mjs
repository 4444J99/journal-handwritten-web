// A bounded poll for a count that must settle before it is asserted (issue #620).
// `read()` returns {count, names}; the poll succeeds on two equal reads `intervalMs` apart whose count
// is at least `min`, and on timeout throws an Error that reports the last count and the names found.
// `sleep` is injectable so a test can run an exact sequence of counts without waiting.
export async function settledCount(read, {min = 0, intervalMs = 100, timeoutMs = 5000, sleep = ms => new Promise(r => setTimeout(r, ms)), what = 'the count'} = {}) {
  let waited = 0, prev = null, last = null;
  for (;;) {
    last = await read();
    if (prev !== null && last.count === prev && last.count >= min) return last;
    prev = last.count;
    if (waited >= timeoutMs) break;
    await sleep(intervalMs);
    waited += intervalMs;
  }
  const names = last.names && last.names.length ? last.names.join('; ') : 'none';
  throw new Error(`${what} did not settle at ${min} or more within ${timeoutMs} ms: last count ${last.count}; found: ${names}`);
}
