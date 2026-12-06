package com.mobicloud.core.security

import java.security.MessageDigest

/**
 * Identifiant de nœud : 16 premiers caractères hexadécimaux du SHA-256 de la clé publique
 * d'identité (encodage X.509). Seule source de cette dérivation : un identifiant annoncé dans
 * un message ne vaut que s'il est retrouvé ainsi à partir de la clé qui a signé.
 */
object NodeIds {
    const val LENGTH = 16

    fun fromPublicKey(publicKeyBytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256")
            .digest(publicKeyBytes)
            .joinToString("") { "%02x".format(it) }
            .take(LENGTH)

    /** Vrai si [nodeId] est bien l'identifiant dérivé de [publicKeyBytes]. */
    fun matches(nodeId: String, publicKeyBytes: ByteArray): Boolean =
        publicKeyBytes.isNotEmpty() && fromPublicKey(publicKeyBytes) == nodeId
}
