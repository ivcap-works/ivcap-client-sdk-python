# Dataset API

The dataset models and loaders live in `ivcap-client` and do not depend on
`ivcap-service` or `ivcap-genomics`. See the [dataset guide](../guides/datasets.md)
for draft resolution, side effects, and caching behavior.

## Models

::: ivcap_client.dataset_model.DatasetAspect

::: ivcap_client.dataset_model.DatasetEntry

::: ivcap_client.dataset_model.OriginalSource

::: ivcap_client.dataset_model.DatasetEntryDownloader

## Resolve a draft and configure loaders

::: ivcap_client.dataset_loader.resolve_dataset

::: ivcap_client.dataset_loader.DatasetLoader

::: ivcap_client.dataset.DefaultDatasetEntryDownloader

## Access resolved entries

::: ivcap_client.dataset.DatasetCollection

::: ivcap_client.dataset_cache.resolve_cache_root

::: ivcap_client.dataset_cache.ScratchCache

The `DatasetCollection` class above is unrelated to the DataFabric
[Collection](collection.md) membership API.