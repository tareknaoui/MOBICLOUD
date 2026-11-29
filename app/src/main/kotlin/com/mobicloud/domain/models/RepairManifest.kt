package com.mobicloud.domain.models

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.Serializable
import kotlinx.serialization.protobuf.ProtoNumber
import java.security.MessageDigest

/**
 * Manifeste de réparation d'un fichier stocké en chiffrer-puis-encoder.
 *
 * Remis par le propriétaire à son Super-Pair pour que celui-ci puisse régénérer un fragment
 * perdu sans le propriétaire et **sans clé** : il ne contient que la structure Reed-Solomon
 * (k, n, taille du chiffré) et les blockId des k + n fragments. Aucune clé, aucun nom, aucune
 * taille ou empreinte du clair ([manifestId] est dérivé des blockId, pas du contenu en clair).
 *
 * Le manifeste n'a pas besoin d'être cru : les blockId sont des SHA-256 de contenu, et un
 * fragment régénéré n'est distribué que si son SHA-256 égale le blockId attendu.
 */
@OptIn(ExperimentalSerializationApi::class)
@Serializable
data class RepairManifest(
    @ProtoNumber(1) val manifestId: String,
    /** nodeId du propriétaire, repris dans le bloc régénéré (comme à l'upload). */
    @ProtoNumber(2) val ownerId: String,
    @ProtoNumber(3) val k: Int,
    @ProtoNumber(4) val n: Int,
    /** Taille du chiffré du fichier : longueur à restituer au décodage Reed-Solomon. */
    @ProtoNumber(5) val ciphertextSize: Long,
    @ProtoNumber(6) val fragments: List<ManifestFragment>
)

@OptIn(ExperimentalSerializationApi::class)
@Serializable
data class ManifestFragment(
    @ProtoNumber(1) val index: Int,
    @ProtoNumber(2) val blockId: String
)

@OptIn(ExperimentalSerializationApi::class)
@Serializable
data class RepairManifestBatch(
    @ProtoNumber(1) val manifests: List<RepairManifest> = emptyList()
)

/**
 * Manifeste de réparation d'une entrée de catalogue, ou null si le fichier n'est pas réparable
 * sans clé (ancien format encoder-puis-chiffrer) ou si son placement est incomplet.
 */
fun CatalogEntry.toRepairManifest(ownerId: String): RepairManifest? {
    if (cipherScheme != CipherScheme.ENCRYPT_THEN_ENCODE || originalFileSize <= 0L) return null
    val fragments = fragmentLocations
        .map { ManifestFragment(it.fragmentIndex, it.fragmentHash) }
        .distinctBy { it.index }
        .sortedBy { it.index }
    if (fragments.size != k + n || fragments.map { it.index } != (0 until k + n).toList()) return null
    val id = MessageDigest.getInstance("SHA-256")
        .digest(fragments.joinToString("|") { it.blockId }.toByteArray(Charsets.UTF_8))
        .joinToString("") { "%02x".format(it) }
    return RepairManifest(
        manifestId = id,
        ownerId = ownerId,
        k = k,
        n = n,
        // Taille du chiffré AES-GCM = clair + tag de 16 octets (voir FileEnvelopeCipher).
        ciphertextSize = originalFileSize + 16,
        fragments = fragments
    )
}
