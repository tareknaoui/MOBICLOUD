package com.mobicloud.domain.models

/**
 * Paire de clés de chiffrement ECIES exportée dans un code de récupération.
 *
 * @property privateKeyPkcs8 clé privée P-256, encodage PKCS#8.
 * @property publicKeyX509 clé publique P-256, encodage X.509.
 */
class EncryptionKeyMaterial(
    val privateKeyPkcs8: ByteArray,
    val publicKeyX509: ByteArray
) {
    /** Efface la clé privée de la mémoire. */
    fun wipe() = privateKeyPkcs8.fill(0)
}
