package com.mobicloud.di

import com.mobicloud.data.repository.FileAvailabilityHistoryStore
import com.mobicloud.data.repository.ReliabilityScoreProviderImpl
import com.mobicloud.domain.usecase.m01_discovery.ITrustScoreProvider
import com.mobicloud.domain.usecase.m08_m09_erasure_coding.AvailabilityHistoryStore
import dagger.Binds
import dagger.Module
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
abstract class ReliabilityModule {
    @Binds
    @Singleton
    abstract fun bindTrustScoreProvider(
        impl: ReliabilityScoreProviderImpl
    ): ITrustScoreProvider

    @Binds
    @Singleton
    abstract fun bindAvailabilityHistoryStore(
        impl: FileAvailabilityHistoryStore
    ): AvailabilityHistoryStore
}
