package mobicloud;

/**
 * Filtre de Bloom du simulateur, aligne sur BloomFilter.kt (application Android) :
 *  - sized(n, p) : m = -n ln p / (ln 2)^2 arrondi au multiple de 64, borne [1024, 4 000 000] ;
 *                  k = (m / n) ln 2 borne [1, 10] ; n = 0 -> (1024, 3)
 *  - salt = 0 : hachage deterministe (un faux positif se repete tant que le contenu ne change pas)
 *  - salt != 0 : hachage dependant du sel, tire a chaque round
 *
 * Le hachage SHA-256 de l'application est remplace par un double hachage 64 bits
 * (SplitMix64), plus rapide, qui a les memes proprietes statistiques pour ce test.
 */
public final class BloomSim {

    public static final int MIN_BITS = 1024;
    public static final int MAX_BITS = 4_000_000;
    public static final int MAX_HASH = 10;

    public final int m;
    public final int k;
    public final long salt;
    private final long[] bits;

    public BloomSim(int m, int k, long salt) {
        this.m = m;
        this.k = k;
        this.salt = salt;
        this.bits = new long[(m + 63) / 64];
    }

    public static BloomSim sized(int n, double fp, long salt) {
        if (n <= 0) return new BloomSim(MIN_BITS, 3, salt);
        double ln2 = Math.log(2.0);
        double raw = Math.ceil(-n * Math.log(fp) / (ln2 * ln2));
        int m = (int) Math.min(MAX_BITS, Math.max(MIN_BITS, Math.ceil(raw / 64.0) * 64));
        int k = (int) Math.min(MAX_HASH, Math.max(1, Math.round((double) m / n * ln2)));
        return new BloomSim(m, k, salt);
    }

    private static long mix(long z) {
        z += 0x9E3779B97F4A7C15L;
        z = (z ^ (z >>> 30)) * 0xBF58476D1CE4E5B9L;
        z = (z ^ (z >>> 27)) * 0x94D049BB133111EBL;
        return z ^ (z >>> 31);
    }

    private int index(long key, int i) {
        long h1 = mix(key ^ mix(salt));
        long h2 = mix(h1 ^ 0x632BE59BD9B4E019L) | 1L;
        return (int) Math.floorMod(h1 + i * h2, (long) m);
    }

    public void add(long key) {
        for (int i = 0; i < k; i++) {
            int x = index(key, i);
            bits[x >>> 6] |= 1L << (x & 63);
        }
    }

    public boolean mightContain(long key) {
        for (int i = 0; i < k; i++) {
            int x = index(key, i);
            if ((bits[x >>> 6] & (1L << (x & 63))) == 0) return false;
        }
        return true;
    }

    public boolean sameBits(BloomSim o) {
        return m == o.m && k == o.k && java.util.Arrays.equals(bits, o.bits);
    }

    /** Taille du filtre sur le fil, en octets. */
    public int wireBytes() {
        return (m + 7) / 8;
    }
}
