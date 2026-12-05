package com.mobicloud.core.security

import com.mobicloud.domain.models.WrappedFileMasterKey
import java.security.KeyFactory
import java.security.spec.ECGenParameterSpec
import java.security.SecureRandom
import java.security.KeyPairGenerator
import java.security.PrivateKey
import java.security.spec.X509EncodedKeySpec
import javax.crypto.Cipher
import javax.crypto.KeyAgreement
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/**
 * Primitives cryptographiques partagées par [FileEnvelopeCipher] (chiffrer-puis-encoder) et
 * [com.mobicloud.domain.usecase.m08_m09_erasure_coding.AssembleDownloadedFileUseCase]
 * (lecture des deux formats).
 *
 * `hkdfSha256` reste dans [HkdfSha256.kt] (impl existante RFC 5869). Ce fichier
 * regroupe l'enveloppe ECIES de la `fileMasterKey` (wrap / unwrap).
 */

/**
 * Story 6.3 — déchiffre la `fileMasterKey` (32 octets) wrappée via ECIES.
 *
 * @throws java.security.GeneralSecurityException si la clé privée est incorrecte ou
 * si le payload AES-GCM est corrompu (tag mismatch).
 */
internal fun unwrapFileMasterKey(
    wrapped: WrappedFileMasterKey,
    recipientPrivateKey: PrivateKey
): ByteArray {
    val ephemeralPublicKey = KeyFactory.getInstance("EC")
        .generatePublic(X509EncodedKeySpec(wrapped.ephemeralPublicKeyBytes))

    val sharedSecret = KeyAgreement.getInstance("ECDH").apply {
        init(recipientPrivateKey)
        doPhase(ephemeralPublicKey, true)
    }.generateSecret()

    val wrappingKey = hkdfSha256(ikm = sharedSecret, info = "ecies_key".toByteArray())
    try {
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(
                Cipher.DECRYPT_MODE,
                SecretKeySpec(wrappingKey, "AES"),
                GCMParameterSpec(128, wrapped.iv)
            )
        }
        return cipher.doFinal(wrapped.encryptedKey)
    } finally {
        sharedSecret.fill(0)
        wrappingKey.fill(0)
    }
}

/**
 * Chiffre la `fileMasterKey` pour [recipientPublicKeyBytes] (ECIES : ECDH éphémère P-256,
 * HKDF-SHA256 "ecies_key", AES-256-GCM). Partagé par les deux schémas de chiffrement.
 */
internal fun wrapFileMasterKey(
    fileMasterKey: ByteArray,
    recipientPublicKeyBytes: ByteArray,
    secureRandom: SecureRandom
): WrappedFileMasterKey {
    val ephemeralKeyPair = KeyPairGenerator.getInstance("EC").apply {
        initialize(ECGenParameterSpec("secp256r1"), secureRandom)
    }.generateKeyPair()

    val recipientPublicKey = KeyFactory.getInstance("EC")
        .generatePublic(X509EncodedKeySpec(recipientPublicKeyBytes))

    val sharedSecret = KeyAgreement.getInstance("ECDH").apply {
        init(ephemeralKeyPair.private)
        doPhase(recipientPublicKey, true)
    }.generateSecret()

    val wrappingKey = hkdfSha256(ikm = sharedSecret, info = "ecies_key".toByteArray())
    try {
        val iv = ByteArray(12).also { secureRandom.nextBytes(it) }
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply {
            init(Cipher.ENCRYPT_MODE, SecretKeySpec(wrappingKey, "AES"), GCMParameterSpec(128, iv))
        }
        return WrappedFileMasterKey(
            ephemeralPublicKeyBytes = ephemeralKeyPair.public.encoded,
            iv = iv,
            encryptedKey = cipher.doFinal(fileMasterKey)
        )
    } finally {
        sharedSecret.fill(0)
        wrappingKey.fill(0)
    }
}

/**
 * Vrai si [publicKeyX509] est la clé publique de [privateKey] : une clé aléatoire enveloppée pour
 * la clé publique doit se rouvrir avec la clé privée. Utilisé avant d'importer une paire de clés
 * de chiffrement depuis un code de récupération.
 */
internal fun encryptionKeyPairMatches(
    privateKey: PrivateKey,
    publicKeyX509: ByteArray,
    secureRandom: SecureRandom = SecureRandom()
): Boolean = runCatching {
    val probe = ByteArray(32).also { secureRandom.nextBytes(it) }
    val wrapped = wrapFileMasterKey(probe, publicKeyX509, secureRandom)
    unwrapFileMasterKey(wrapped, privateKey).contentEquals(probe)
}.getOrDefault(false)
