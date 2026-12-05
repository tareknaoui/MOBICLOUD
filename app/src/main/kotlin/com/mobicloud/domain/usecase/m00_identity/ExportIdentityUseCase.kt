package com.mobicloud.domain.usecase.m00_identity

import android.util.Base64
import com.mobicloud.core.security.RecoveryCodeCipher
import com.mobicloud.domain.models.CatalogEntry
import com.mobicloud.domain.repository.CatalogRepository
import com.mobicloud.domain.repository.SecurityRepository
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Code de récupération : clés privées (identité + chiffrement) et catalogue, **scellés par une
 * phrase de passe** ([RecoveryCodeCipher]). Le code obtenu (préfixe `MC2.`) ne révèle rien sans
 * la phrase ; l'ancien export en Base64 simple donnait les clés privées à quiconque voyait
 * l'écran, le presse-papiers ou une capture.
 */
@Singleton
class ExportIdentityUseCase @Inject constructor(
    private val securityRepository: SecurityRepository,
    private val catalogRepository: CatalogRepository
) {
    suspend operator fun invoke(passphrase: CharArray): Result<String> {
        try {
            RecoveryCodeCipher.requireValidPassphrase(passphrase)
        } catch (e: RecoveryCodeCipher.WeakPassphraseException) {
            return Result.failure(e)
        }
        val keyCode = securityRepository.exportRecoveryCode()
            .getOrElse { return Result.failure(it) }

        // Decode 4-part key payload, append catalog as 5th part.
        val decoded = Base64.decode(keyCode.trim(), Base64.URL_SAFE).toString(Charsets.UTF_8)
        val entries: List<CatalogEntry> = runCatching {
            catalogRepository.getActiveEntriesFlow().first()
        }.getOrDefault(emptyList())

        val catalogJson = Json.encodeToString(entries)
        val combined = "$decoded|$catalogJson".toByteArray(Charsets.UTF_8)
        return runCatching {
            val sealed = withContext(Dispatchers.Default) {
                RecoveryCodeCipher.seal(combined, passphrase)        // PBKDF2 : ~1 s, hors thread UI
            }
            RecoveryCodeCipher.PREFIX + Base64.encodeToString(sealed, Base64.URL_SAFE or Base64.NO_WRAP)
        }.also { combined.fill(0) }
    }
}
