package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.core.security.RecoveryCodeCipher
import com.mobicloud.domain.models.CatalogEntry
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import com.mobicloud.domain.repository.CatalogRepository
import com.mobicloud.domain.repository.IdentityRepository
import com.mobicloud.domain.repository.SecurityRepository
import kotlinx.serialization.json.Json
import java.security.MessageDigest
import javax.inject.Inject
import javax.inject.Singleton

private val lenientJson = Json { ignoreUnknownKeys = true }

/**
 * Résultat d'un import d'identité.
 *
 * [previousOwnerPubKeyHash] est non-null uniquement si l'appareil avait déjà une identité
 * distincte avant le restore — utile pour proposer à l'utilisateur de supprimer les anciennes
 * données catalogue liées à cette identité.
 */
data class ImportIdentityResult(val previousOwnerPubKeyHash: String?)

/** Le code est scellé (préfixe `MC2.`) et aucune phrase de passe n'a été fournie. */
class PassphraseRequiredException :
    IllegalArgumentException("Ce code de récupération est protégé : saisissez sa phrase de passe.")

@Singleton
class ImportIdentityUseCase @Inject constructor(
    private val securityRepository: SecurityRepository,
    private val identityRepository: IdentityRepository,
    private val catalogRepository: CatalogRepository
) {
    /**
     * @param passphrase phrase de passe du code, obligatoire pour un code scellé (préfixe
     *   `MC2.`, voir [ExportIdentityUseCase]). Les anciens codes en clair restent acceptés
     *   sans phrase, pour ne pas bloquer un utilisateur qui en a noté un.
     */
    suspend operator fun invoke(code: String, passphrase: CharArray? = null): Result<ImportIdentityResult> {
        // Capturer l'ancienne identité avant de l'écraser — lecture SANS génération
        // (sinon un téléphone vierge fabriquerait un keypair jetable et déclencherait
        // un faux positif "données précédentes détectées").
        val previousPubKeyHash = identityRepository.peekIdentity()
            .getOrNull()
            ?.let { sha256Hex(it.publicKeyBytes) }

        // Decode full payload — may have 4 parts (keys only) or 5 parts (keys + catalog).
        val trimmed = code.trim()
        val decoded = if (trimmed.startsWith(RecoveryCodeCipher.PREFIX)) {
            if (passphrase == null || passphrase.isEmpty()) {
                return Result.failure(PassphraseRequiredException())
            }
            val blob = runCatching {
                Base64.decode(trimmed.removePrefix(RecoveryCodeCipher.PREFIX), Base64.URL_SAFE)
            }.getOrElse { return Result.failure(IllegalArgumentException("Code de récupération invalide.")) }
            runCatching {
                withContext(Dispatchers.Default) { RecoveryCodeCipher.open(blob, passphrase) }
                    .toString(Charsets.UTF_8)
            }.getOrElse { return Result.failure(it) }
        } else {
            runCatching {
                Base64.decode(trimmed, Base64.URL_SAFE).toString(Charsets.UTF_8)
            }.getOrElse { return Result.failure(IllegalArgumentException("Code de récupération invalide.")) }
        }

        // Split with limit=5 so catalog JSON (part 5) is never broken on a hypothetical pipe.
        val parts = decoded.split("|", limit = 5)
        if (parts.size < 4) return Result.failure(IllegalArgumentException("Code de récupération invalide."))

        // Reconstruct identity-only code (parts 0–3) for SecurityRepository.
        val identityPayload = parts.take(4).joinToString("|")
        val identityCode = Base64.encodeToString(
            identityPayload.toByteArray(Charsets.UTF_8),
            Base64.URL_SAFE or Base64.NO_WRAP
        )

        val identity = securityRepository.importFromRecoveryCode(identityCode)
            .getOrElse { return Result.failure(it) }
        identityRepository.restoreIdentity(identity)
            .getOrElse { return Result.failure(it) }

        // Restore catalog if present (part 5).
        if (parts.size == 5) {
            runCatching {
                val entries = lenientJson.decodeFromString<List<CatalogEntry>>(parts[4])
                entries.forEach { catalogRepository.insertOwnerEntry(it) }
            }
            // Catalog restore failure is non-fatal: identity is already restored.
        }

        // Retourner l'ancien hash seulement s'il diffère du nouveau (identité réellement changée).
        val newPubKeyHash = sha256Hex(identity.publicKeyBytes)
        val hasPriorData = previousPubKeyHash != null && previousPubKeyHash != newPubKeyHash
        return Result.success(ImportIdentityResult(if (hasPriorData) previousPubKeyHash else null))
    }

    private fun sha256Hex(bytes: ByteArray): String =
        MessageDigest.getInstance("SHA-256")
            .digest(bytes)
            .joinToString("") { "%02x".format(it) }
}
