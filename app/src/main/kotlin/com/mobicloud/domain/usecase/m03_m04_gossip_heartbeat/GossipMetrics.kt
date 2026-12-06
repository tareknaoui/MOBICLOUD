package com.mobicloud.domain.usecase.m03_m04_gossip_heartbeat

/**
 * Compteurs de trafic du gossip (R2-6 / R2-4), agrégés en mémoire et vidés une fois par
 * [windowMs] dans une seule ligne GOSSIP_TRAFFIC d'events.csv.
 *
 * Le gossip tourne toutes les 2 s : une ligne par message ferait ~200 000 lignes par jour et
 * par téléphone, et ces écritures fausseraient les mesures d'énergie (R2-8).
 *
 * Les octets comptés sont ceux du message protobuf sérialisé (charge utile), sans l'en-tête de
 * trame du relais ni TLS. Thread-safe.
 */
class GossipMetrics(private val windowMs: Long = DEFAULT_WINDOW_MS) {

    enum class Kind(val key: String) { BLOOM("bloom"), DELTA_REQ("req"), DELTA_RESP("resp") }
    enum class Direction(val key: String) { TX("tx"), RX("rx") }

    /** Contenu d'une fenêtre. [detail] : clé=valeur séparés par `;`, lus par analyze-gossip.py. */
    data class Window(
        val startMs: Long,
        val endMs: Long,
        val totalBytes: Long,
        val rounds: Long,
        val detail: String
    )

    private val lock = Any()
    private var windowStart = -1L
    private val bytes = LongArray(Kind.entries.size * Direction.entries.size)
    private val messages = LongArray(Kind.entries.size * Direction.entries.size)
    private var entriesTx = 0L
    private var entriesRx = 0L
    private var rounds = 0L
    private var inSync = 0L
    private var antiEntropy = 0L
    private var learned = 0L

    private fun idx(kind: Kind, dir: Direction) = kind.ordinal * Direction.entries.size + dir.ordinal

    /** Un message de [byteCount] octets transportant [entries] entrées DHT. */
    fun message(kind: Kind, dir: Direction, byteCount: Int, entries: Int = 0, nowMs: Long) = synchronized(lock) {
        start(nowMs)
        bytes[idx(kind, dir)] += byteCount.toLong()
        messages[idx(kind, dir)] += 1
        if (dir == Direction.TX) entriesTx += entries else entriesRx += entries
    }

    /** Un cycle initié localement (au moins un pair actif). */
    fun round(nowMs: Long) = synchronized(lock) { start(nowMs); rounds++ }

    /** Bloom reçu identique au nôtre et rien à pousser : aucun échange. */
    fun inSync(nowMs: Long) = synchronized(lock) { start(nowMs); inSync++ }

    /** DELTA_REQ envoyé avec la liste exacte des clés au lieu d'un Bloom. */
    fun antiEntropy(nowMs: Long) = synchronized(lock) { start(nowMs); antiEntropy++ }

    /** Entrée DHT inconnue reçue par le gossip. */
    fun learned(nowMs: Long) = synchronized(lock) { start(nowMs); learned++ }

    /**
     * Renvoie et remet à zéro la fenêtre si elle dure depuis au moins [windowMs], sinon null.
     * Une fenêtre sans aucune activité n'est pas émise.
     */
    fun drainIfDue(nowMs: Long): Window? = synchronized(lock) {
        if (windowStart < 0 || nowMs - windowStart < windowMs) return null
        val total = bytes.sum()
        val w = Window(
            startMs = windowStart,
            endMs = nowMs,
            totalBytes = total,
            rounds = rounds,
            detail = buildString {
                append("window_ms=").append(nowMs - windowStart)
                append(";rounds=").append(rounds)
                for (k in Kind.entries) for (d in Direction.entries) {
                    append(';').append(d.key).append('_').append(k.key).append("_b=").append(bytes[idx(k, d)])
                    append(';').append(d.key).append('_').append(k.key).append("_n=").append(messages[idx(k, d)])
                }
                append(";entries_tx=").append(entriesTx)
                append(";entries_rx=").append(entriesRx)
                append(";in_sync=").append(inSync)
                append(";anti_entropy=").append(antiEntropy)
                append(";learned=").append(learned)
            }
        )
        reset()
        return w
    }

    private fun start(nowMs: Long) {
        if (windowStart < 0) windowStart = nowMs
    }

    private fun reset() {
        windowStart = -1L
        bytes.fill(0); messages.fill(0)
        entriesTx = 0; entriesRx = 0; rounds = 0; inSync = 0; antiEntropy = 0; learned = 0
    }

    companion object {
        const val DEFAULT_WINDOW_MS = 60_000L
    }
}
