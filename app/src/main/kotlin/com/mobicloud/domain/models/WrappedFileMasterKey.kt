package com.mobicloud.domain.models

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.Serializable
import kotlinx.serialization.protobuf.ProtoNumber

/**
 * `fileMasterKey` chiffrée pour le propriétaire (ECIES, voir `wrapFileMasterKey`).
 *
 * @property version format de l'enveloppe :
 *   - [VERSION_LEGACY] (1, valeur par défaut des enveloppes déjà stockées) : AES-GCM sans AAD ;
 *   - [VERSION_BOUND] (2) : AAD = contexte + identifiant du fichier + clé éphémère, l'enveloppe
 *     ne se déchiffre que sous l'entrée de catalogue du fichier pour lequel elle a été faite.
 */
@OptIn(ExperimentalSerializationApi::class)
@Serializable
data class WrappedFileMasterKey(
    @ProtoNumber(1) val ephemeralPublicKeyBytes: ByteArray,
    @ProtoNumber(2) val iv: ByteArray,
    @ProtoNumber(3) val encryptedKey: ByteArray,
    @ProtoNumber(4) val version: Int = VERSION_LEGACY
) {
    companion object {
        const val VERSION_LEGACY = 1
        const val VERSION_BOUND = 2
    }

    init {
        require(ephemeralPublicKeyBytes.isNotEmpty()) { "ephemeralPublicKeyBytes must not be empty" }
        require(iv.size == 12) { "iv must be 12 bytes (96-bit), got ${iv.size}" }
        require(encryptedKey.isNotEmpty()) { "encryptedKey must not be empty" }
    }

    override fun equals(other: Any?): Boolean {
        if (this === other) return true
        if (other !is WrappedFileMasterKey) return false
        return ephemeralPublicKeyBytes.contentEquals(other.ephemeralPublicKeyBytes) &&
                iv.contentEquals(other.iv) &&
                encryptedKey.contentEquals(other.encryptedKey) &&
                version == other.version
    }

    override fun hashCode(): Int {
        var result = ephemeralPublicKeyBytes.contentHashCode()
        result = 31 * result + iv.contentHashCode()
        result = 31 * result + encryptedKey.contentHashCode()
        result = 31 * result + version
        return result
    }
}
