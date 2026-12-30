package org.openkitty.custody.application;

import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.function.Function;

/** A small bounded cache. Its keys are object ids (or tuples of them), so an entry can never be stale. */
public final class Lru<K, V> {

  private final Map<K, V> entries;

  public Lru(int capacity) {
    this.entries =
        new LinkedHashMap<>(16, 0.75f, true) {
          private static final long serialVersionUID = 1L;

          @Override
          protected boolean removeEldestEntry(Map.Entry<K, V> eldest) {
            return size() > capacity;
          }
        };
  }

  /** The cached value, or the loaded one. The loader runs outside the lock; two callers may both load. */
  public V get(K key, Function<K, V> loader) {
    Optional<V> cached = peek(key);
    if (cached.isPresent()) {
      return cached.get();
    }
    V loaded = Objects.requireNonNull(loader.apply(key), "a loader loads a value");
    put(key, loaded);
    return loaded;
  }

  public Optional<V> peek(K key) {
    synchronized (entries) {
      return Optional.ofNullable(entries.get(key));
    }
  }

  public void put(K key, V value) {
    synchronized (entries) {
      entries.put(key, Objects.requireNonNull(value, "value"));
    }
  }
}
