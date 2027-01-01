package org.openkitty.custody.application;

import static org.assertj.core.api.Assertions.assertThat;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;

/** A value that is costly to compute is computed once, however many ask for it at once. */
class LruTest {

  @Test
  void manyWhoAskAtOnceForOneKeyComputeItOnce() throws Exception {
    Lru<String, String> cache = new Lru<>(4);
    AtomicInteger computed = new AtomicInteger();
    CountDownLatch computing = new CountDownLatch(1);
    CountDownLatch release = new CountDownLatch(1);
    ExecutorService pool = Executors.newFixedThreadPool(8);
    try {
      List<Future<String>> answers = new ArrayList<>();
      for (int i = 0; i < 8; i++) {
        answers.add(
            pool.submit(
                () ->
                    cache.once(
                        "tree",
                        key -> {
                          computed.incrementAndGet();
                          computing.countDown();
                          await(release);
                          return "answer";
                        },
                        any -> true)));
      }
      assertThat(computing.await(10, TimeUnit.SECONDS)).isTrue();
      Thread.sleep(200); // the others have arrived, and wait
      release.countDown();
      for (Future<String> answer : answers) {
        assertThat(answer.get(10, TimeUnit.SECONDS)).isEqualTo("answer");
      }
      assertThat(computed).hasValue(1);
      assertThat(cache.once("tree", key -> "another", any -> true)).isEqualTo("answer");
    } finally {
      pool.shutdownNow();
    }
  }

  @Test
  void whatIsNotToBeKeptIsComputedAgain() {
    Lru<String, String> cache = new Lru<>(4);
    assertThat(cache.once("tree", key -> "incomplete", any -> false)).isEqualTo("incomplete");
    assertThat(cache.once("tree", key -> "complete", any -> true)).isEqualTo("complete");
    assertThat(cache.once("tree", key -> "later", any -> true)).isEqualTo("complete");
  }

  private static void await(CountDownLatch latch) {
    try {
      latch.await(10, TimeUnit.SECONDS);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }
}
