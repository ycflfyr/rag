<script setup lang="ts">
defineProps<{ busy?: boolean; error?: string; waiting?: string }>()
</script>
<template>
  <p v-if="error" class="notice error" role="alert">{{ error }}</p>
  <p v-else-if="busy" class="muted" role="status">{{ waiting || '正在加载…' }}</p>
</template>
