const { createClient } = require('redis');
require('dotenv').config();

const redisConfig = {
  host: process.env.REDIS_HOST || 'localhost',
  port: parseInt(process.env.REDIS_PORT, 10) || 6379,
  password: process.env.REDIS_PASSWORD || undefined,
  defaultTTL: parseInt(process.env.REDIS_TTL, 10) || 300, // 5 minutes default
};

let redisClient = null;
let isConnected = false;

/**
 * Initialize the Redis client with graceful reconnect handling.
 * If Redis is unavailable, the backend continues operating directly with MySQL.
 */
async function initRedis() {
  try {
    console.log(`[Redis] Connecting to Redis at ${redisConfig.host}:${redisConfig.port}...`);

    redisClient = createClient({
      password: redisConfig.password || undefined,
      socket: {
        host: redisConfig.host,
        port: redisConfig.port,
        connectTimeout: 5000,
        reconnectStrategy: (retries) => {
          // Retry with capped backoff up to 5 seconds
          return Math.min(retries * 500, 5000);
        },
      },
    });

    redisClient.on('ready', () => {
      isConnected = true;
      console.log(`✅ [Redis] Connected and ready at ${redisConfig.host}:${redisConfig.port}`);
    });

    redisClient.on('end', () => {
      isConnected = false;
      console.log('ℹ️ [Redis] Connection closed.');
    });

    redisClient.on('error', (err) => {
      if (isConnected) {
        console.error(`⚠️ [Redis] Connection error: ${err.message}`);
      }
      isConnected = false;
    });

    await redisClient.connect();
    return redisClient;
  } catch (err) {
    isConnected = false;
    console.warn(`⚠️ [Redis] Could not connect on startup (${err.message}). Falling back to MySQL directly.`);
    return null;
  }
}

/**
 * Check if Redis is currently connected and responsive.
 */
async function pingRedis() {
  if (!redisClient || !redisClient.isReady) {
    return false;
  }
  try {
    const reply = await redisClient.ping();
    return reply === 'PONG';
  } catch {
    return false;
  }
}

/**
 * Read a JSON value from Redis cache by key.
 * Returns null on cache miss or if Redis is unavailable.
 */
async function getCache(key) {
  if (!redisClient || !redisClient.isReady) return null;
  try {
    const cached = await redisClient.get(key);
    return cached ? JSON.parse(cached) : null;
  } catch (err) {
    console.warn(`⚠️ [Redis] Failed to read key "${key}": ${err.message}`);
    return null;
  }
}

/**
 * Store a JSON-serializable value in Redis with an expiration TTL (in seconds).
 */
async function setCache(key, value, ttlSeconds = redisConfig.defaultTTL) {
  if (!redisClient || !redisClient.isReady) return false;
  try {
    await redisClient.set(key, JSON.stringify(value), { EX: ttlSeconds });
    return true;
  } catch (err) {
    console.warn(`⚠️ [Redis] Failed to write key "${key}": ${err.message}`);
    return false;
  }
}

/**
 * Invalidate cached note lists, search results, and optionally a specific note ID.
 */
async function invalidateNotesCache() {
  if (!redisClient || !redisClient.isReady) return;
  try {
    let cursor = 0;
    const keysToDelete = [];

    do {
      const reply = await redisClient.scan(cursor, {
        MATCH: 'notes:*',
        COUNT: 100,
      });
      cursor = reply.cursor;
      if (reply.keys && reply.keys.length > 0) {
        keysToDelete.push(...reply.keys);
      }
    } while (cursor !== 0);

    if (keysToDelete.length > 0) {
      await redisClient.del(keysToDelete);
    }
  } catch (err) {
    console.warn(`⚠️ [Redis] Failed to invalidate cache: ${err.message}`);
  }
}

function getRedisClient() {
  return redisClient;
}

module.exports = {
  initRedis,
  pingRedis,
  getCache,
  setCache,
  invalidateNotesCache,
  getRedisClient,
};
