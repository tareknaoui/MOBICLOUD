package com.mobicloud.data.repository

import android.content.Context
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.AvailabilityHistoryStore
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.AvailabilitySnapshot
import dagger.hilt.android.qualifiers.ApplicationContext
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import java.io.File
import javax.inject.Inject
import javax.inject.Singleton

/**
 * Historique de disponibilité des pairs dans un fichier JSON privé de l'application
 * (quelques Ko : au plus 168 compteurs horaires par pair). Écriture atomique par renommage.
 */
@Singleton
class FileAvailabilityHistoryStore @Inject constructor(
    @ApplicationContext private val context: Context
) : AvailabilityHistoryStore {

    private val json = Json { ignoreUnknownKeys = true }
    private val file: File get() = File(context.filesDir, FILE_NAME)

    override suspend fun load(): AvailabilitySnapshot? = withContext(Dispatchers.IO) {
        val f = file
        if (!f.exists()) return@withContext null
        runCatching { json.decodeFromString(AvailabilitySnapshot.serializer(), f.readText()) }.getOrNull()
    }

    override suspend fun save(snapshot: AvailabilitySnapshot) = withContext(Dispatchers.IO) {
        val tmp = File(context.filesDir, "$FILE_NAME.tmp")
        tmp.writeText(json.encodeToString(AvailabilitySnapshot.serializer(), snapshot))
        if (!tmp.renameTo(file)) {
            file.delete()
            tmp.renameTo(file)
        }
        Unit
    }

    private companion object {
        const val FILE_NAME = "peer_availability.json"
    }
}
