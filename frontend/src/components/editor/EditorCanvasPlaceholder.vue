<template>
  <pre style="white-space:pre-wrap">{{ JSON.stringify(deck.deck_json, null, 2).slice(0, 500) }}</pre>
</template>

<script setup>
defineProps(['deck'])
</script>
