package com.mobicloud.domain.usecase.m06_m07_repair_migration

import com.mobicloud.domain.models.RepairManifest
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Manifestes de réparation connus du nœud (les siens, et ceux reçus des membres quand il est
 * Super-Pair). En mémoire : les propriétaires les ré-annoncent périodiquement et à chaque
 * changement de Super-Pair ([AnnounceRepairManifestsUseCase]), un nouveau Super-Pair les reçoit
 * donc sans état persistant. Taille bornée ([MAX_MANIFESTS]) : les plus anciens sont évincés.
 */
@Singleton
class RepairManifestStore @Inject constructor() {

    private val byId = LinkedHashMap<String, RepairManifest>()
    private val idByBlock = HashMap<String, String>()

    @Synchronized
    fun putAll(manifests: Collection<RepairManifest>) {
        for (m in manifests) {
            if (!isWellFormed(m)) continue
            byId.remove(m.manifestId)?.let { old -> old.fragments.forEach { idByBlock.remove(it.blockId) } }
            byId[m.manifestId] = m
            m.fragments.forEach { idByBlock[it.blockId] = m.manifestId }
        }
        while (byId.size > MAX_MANIFESTS) {
            val oldest = byId.entries.first()
            oldest.value.fragments.forEach { idByBlock.remove(it.blockId) }
            byId.remove(oldest.key)
        }
    }

    @Synchronized
    fun findByBlockId(blockId: String): RepairManifest? = idByBlock[blockId]?.let { byId[it] }

    @Synchronized
    fun size(): Int = byId.size

    private fun isWellFormed(m: RepairManifest): Boolean =
        m.k >= 1 && m.n >= 1 && m.k + m.n <= 255 && m.ciphertextSize > 0 &&
            m.fragments.size == m.k + m.n &&
            m.fragments.map { it.index }.sorted() == (0 until m.k + m.n).toList()

    companion object {
        const val MAX_MANIFESTS = 10_000
    }
}
