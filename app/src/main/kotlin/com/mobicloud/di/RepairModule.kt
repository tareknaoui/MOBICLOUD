package com.mobicloud.di

import com.mobicloud.domain.usecase.m06_m07_repair_migration.AnnounceRepairManifestsUseCase
import com.mobicloud.domain.usecase.m06_m07_repair_migration.LostBlockRegenerator
import com.mobicloud.domain.usecase.m06_m07_repair_migration.RegenerateLostBlockUseCase
import com.mobicloud.domain.usecase.m06_m07_repair_migration.RepairManifestAnnouncer
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent

/** Réparation déléguée sans clé (chiffrer-puis-encoder). */
@Module
@InstallIn(SingletonComponent::class)
abstract class RepairModule {
    @Binds abstract fun bindLostBlockRegenerator(impl: RegenerateLostBlockUseCase): LostBlockRegenerator
    @Binds abstract fun bindRepairManifestAnnouncer(impl: AnnounceRepairManifestsUseCase): RepairManifestAnnouncer
}
