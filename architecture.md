# Projectclient architecture

## Encrypted private-key cache

### Why cache parsed keys

`JWTAuth` and `TrustedSystemAuth` need usable RSA private keys to sign their
respective JWTs. When a configured key is an encrypted PEM, each new auth
instance must decrypt and parse it before it can sign. Applications that create
short-lived authenticated clients for downstream operations can otherwise pay
the private-key parsing cost repeatedly across instances. Both auth classes
share the same cache, keyed by the encrypted PEM and passphrase.

A local benchmark using encrypted 4096-bit RSA keys measured PEM decryption and
parsing at about 336-359 ms, while signing the JWT took about 7-8 ms. Those
measurements are environment-specific, but they showed parsing—not the RSA
signature operation—to be the expensive repeated work.

The module-level cache stores parsed RSA private-key objects, not JWT bearer
tokens. JWTs are still created and signed by each auth instance and retain
their normal claims, key ID, RS256 algorithm, and five-minute expiration.

### Cache behavior

- The cache is process-local; a process restart clears it.
- It holds at most 128 entries per process.
- Each entry has a non-sliding 15-minute TTL. Access does not extend its
  lifetime. Expired entries are removed when the cache is next accessed; this
  is not secure memory erasure.
- The lookup key is a SHA-256 digest of the encrypted PEM and passphrase. A
  changed PEM or passphrase produces a distinct cache entry. The digest avoids
  retaining another copy of the input strings as cache keys; it is not
  encryption or a substitute for protecting the original credentials.
- A reentrant lock protects lookup, expiry, insertion, and parsing. Concurrent
  misses for the same key therefore do not each perform the expensive parse.
- Only parsed RSA private keys are cached; non-RSA key material is rejected.

The cached object remains in process memory until eviction, a later lookup
removes it after expiry, or the process exits. Python does not guarantee
securely wiping private-key objects from memory. As with any process that
performs signing, protect the process and its credentials accordingly.

### Why not `functools.lru_cache`

An LRU cache provides a maximum entry count, but it does not expire entries by
time. A frequently used key could therefore remain cached indefinitely, which
does not meet the deliberate 15-minute reuse window. Also, although
`functools.lru_cache` keeps its internal state coherent across threads,
simultaneous calls for the same uncached key may still execute the wrapped
function more than once. Parsing under the custom cache's lock ensures one
miss at a time and prevents that duplicate expensive work.

The custom cache makes the important constraints explicit together: a hard
capacity bound, time-based expiry, digest-based identity, RSA type validation,
and serialized initialization. This is a bounded performance optimization,
not a change to JWT verification or a key revocation mechanism.
