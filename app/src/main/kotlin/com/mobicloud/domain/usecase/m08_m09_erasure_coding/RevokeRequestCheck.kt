package com.mobicloud.domain.usecase.m08_m09_erasure_coding

import com.mobicloud.core.security.NodeIds
import com.mobicloud.domain.models.PLAN_TIMESTAMP_WINDOW_MS
import com.mobicloud.domain.models.RevokeBlockMessage
import kotlin.math.abs

/**
 * Contrôles d'une demande de suppression de bloc (REVOKE_BLOCK) reçue d'un pair, communs au
 * canal relay et au canal TCP.
 *
 * Une demande n'est exécutée que si :
 * 1. elle est récente (±[PLAN_TIMESTAMP_WINDOW_MS], anti-rejeu) ;
 * 2. le blockId est un SHA-256 hexadécimal ;
 * 3. **`ownerNodeId` est l'identifiant dérivé de `ownerPublicKeyBytes`** : sans ce lien, un
 *    pair pouvait signer avec sa propre clé en annonçant l'identifiant d'un autre et faire
 *    supprimer ses fragments ;
 * 4. la signature de `revoke:<blockId>|ts=<timestamp>` est valide pour cette clé ;
 * 5. (côté appelant) le bloc hébergé appartient bien à `ownerNodeId`.
 */
object RevokeRequestCheck {

    enum class Rejection(val reason: String) {
        STALE("hors fenêtre temporelle"),
        BAD_BLOCK_ID("blockId invalide"),
        OWNER_KEY_MISMATCH("ownerNodeId ne correspond pas à la clé publique"),
        BAD_SIGNATURE("signature invalide"),
        NOT_OWNER("le bloc n'appartient pas au demandeur")
    }

    private val BLOCK_ID_REGEX = Regex("^[0-9a-f]{64}$")

    fun signedPayload(blockId: String, timestampMs: Long): ByteArray =
        "revoke:$blockId|ts=$timestampMs".toByteArray()

    /**
     * Contrôles 1 à 4. Renvoie `null` si la demande est recevable, sinon la raison du refus.
     * La signature n'est vérifiée qu'en dernier, après les contrôles peu coûteux.
     */
    suspend fun check(
        msg: RevokeBlockMessage,
        nowMs: Long,
        verifySignature: suspend (data: ByteArray, signature: ByteArray, publicKey: ByteArray) -> Boolean
    ): Rejection? {
        if (abs(nowMs - msg.timestampMs) > PLAN_TIMESTAMP_WINDOW_MS) return Rejection.STALE
        if (!BLOCK_ID_REGEX.matches(msg.blockId)) return Rejection.BAD_BLOCK_ID
        if (!NodeIds.matches(msg.ownerNodeId, msg.ownerPublicKeyBytes)) return Rejection.OWNER_KEY_MISMATCH
        val valid = runCatching {
            verifySignature(signedPayload(msg.blockId, msg.timestampMs), msg.signatureBytes, msg.ownerPublicKeyBytes)
        }.getOrDefault(false)
        return if (valid) null else Rejection.BAD_SIGNATURE
    }

    /** Contrôle 5, une fois le bloc hébergé lu. */
    fun checkOwner(msg: RevokeBlockMessage, hostedBlockOwnerId: String): Rejection? =
        if (hostedBlockOwnerId == msg.ownerNodeId) null else Rejection.NOT_OWNER
}
