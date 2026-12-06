package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.domain.models.EncryptionKeyMaterial

/**
 * Contenu d'un code de récupération, avant scellement par phrase de passe.
 *
 * Format v2 : `v2|<clé privée PKCS#8, Base64>|<clé publique X.509, Base64>[|<catalogue JSON>]`.
 * Seule la paire de chiffrement est transportée : l'identité (clé de signature) reste dans le
 * Keystore matériel de chaque téléphone et n'est jamais exportée.
 *
 * Anciens formats lus pour compatibilité :
 * `<idPriv>|<idPub>|<encPriv>|<encPub>[|<catalogue>]` (codes en clair, sauvegardes cloud). Les
 * deux premières parties sont ignorées : c'était une clé d'identité logicielle créée à l'export,
 * jamais celle qui signait sur l'ancien téléphone.
 */
object RecoveryPayload {

    private const val V2 = "v2"

    class Decoded(val keys: EncryptionKeyMaterial, val catalogJson: String?)

    fun encode(keys: EncryptionKeyMaterial, catalogJson: String? = null): String {
        val head = "$V2|${b64(keys.privateKeyPkcs8)}|${b64(keys.publicKeyX509)}"
        return if (catalogJson != null) "$head|$catalogJson" else head
    }

    /** @throws IllegalArgumentException contenu illisible. */
    fun decode(text: String): Decoded {
        val (priv, pub, catalog) = if (text.startsWith("$V2|")) {
            // limit = 4 : le JSON du catalogue n'est jamais coupé sur un « | ».
            val parts = text.split("|", limit = 4)
            require(parts.size >= 3) { INVALID }
            Triple(parts[1], parts[2], parts.getOrNull(3))
        } else {
            val parts = text.split("|", limit = 5)
            require(parts.size >= 4) { INVALID }
            Triple(parts[2], parts[3], parts.getOrNull(4))
        }
        val keys = runCatching { EncryptionKeyMaterial(unb64(priv), unb64(pub)) }
            .getOrElse { throw IllegalArgumentException(INVALID) }
        require(keys.privateKeyPkcs8.isNotEmpty() && keys.publicKeyX509.isNotEmpty()) { INVALID }
        return Decoded(keys, catalog?.takeIf { it.isNotBlank() })
    }

    private const val INVALID = "Code de récupération invalide."

    private fun b64(bytes: ByteArray) = Base64.encodeToString(bytes, Base64.NO_WRAP)
    private fun unb64(s: String) = Base64.decode(s, Base64.NO_WRAP)
}
