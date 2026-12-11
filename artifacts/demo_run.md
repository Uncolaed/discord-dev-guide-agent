# Demo run

Provider: `ChatGoogleGenerativeAI`. Generated 2026-12-10 21:26:03.

## Docs only

**Q:** My embedded web app inside Discord gets blocked by the browser's Content Security Policy whenever it tries to fetch data from my external backend API. Why is this happening and how do I fix it?

**Tools:** `search_discord_docs`  
**Latency:** 12.6s  
**Thread:** `docs-csp`

**A:**

This is happening because Discord Activities are "sandboxed" via a Discord proxy to hide users' IP addresses and block requests to unauthorized or potentially malicious endpoints (`developers/activities/development-guides/networking.mdx > Using External Resources`). When your app attempts to fetch data directly from an external backend API URL that hasn't been mapped through Discord's system, the browser blocks it due to the enforced Content Security Policy (CSP), resulting in a `blocked:csp` error.

To fix this, you need to configure **URL Mappings** in the Discord Developer Portal and use the Embedded App SDK's `patchUrlMappings` API in your application code (`developers/activities/development-guides/networking.mdx > Using External Resources`).

### How to Fix It

1. **Configure URL Mappings in the Developer Portal:**
   Go to your application's settings in the Discord Developer Portal and set up a URL mapping that points a relative path to your external backend domain (e.g., mapping `/api` to your backend domain).

2. **Use `patchUrlMappings` in your code:**
   When initializing your application, use the Embedded App SDK to patch the URL mappings so that requests to your relative paths are properly proxied (`developers/activities/development-guides/networking.mdx > Using External Resources`):

   ```javascript
   import {patchUrlMappings} from '@discord/embedded-app-sdk';
   const isProd = process.env.NODE_ENV === 'production'; // Adjust based on your env check

   async function setupApp() {
     if (isProd) {
       patchUrlMappings([{prefix: '/api', target: 'your-backend-api.com'}]);
     }
     // Continue app initialization...
   }
   ```

*(Note: `patchUrlMappings` modifies global variables like `fetch`, `WebSocket`, and `XMLHttpRequest.prototype.open` to route requests through the Discord proxy properly.)*

## Docs only

**Q:** What is the Gateway Close Event code for Invalid Shard, and can you reconnect?

**Tools:** `search_discord_docs`  
**Latency:** 2.77s  
**Thread:** `docs-gateway`

**A:**

The Gateway Close Event code for **Invalid shard** is **`4010`**, with the explanation: *"You sent us an invalid shard when identifying."*

Regarding whether you can reconnect, the documentation indicates that you **cannot** reconnect automatically for this code (`false`), as it requires fixing your sharding configuration first (to prevent broken reconnect loops).

Source: `developers/topics/opcodes-and-status-codes.mdx > Gateway > Gateway Close Event Codes`

## Time only

**Q:** What's today's date?

**Tools:** `get_time`  
**Latency:** 1.05s  
**Thread:** `time`

**A:**

Today's date is December 10, 2026.

## Both tools, turn 1

**Q:** What are Linked Roles in Discord?

**Tools:** `search_discord_docs`  
**Latency:** 6.4s  
**Thread:** `linked-roles`

**A:**

Linked roles are a type of role in Discord that require a user to connect to a third-party service and meet defined criteria (`developers/tutorials/configuring-app-metadata-for-linked-roles.mdx > Configuring App Metadata for Linked Roles`). 

Key aspects of linked roles include:
* **Criteria:** A role's criteria can be as simple as connecting to the service, or more specific requirements like having a verified account, specific stats, or a certain number of followers (`developers/tutorials/configuring-app-metadata-for-linked-roles.mdx > Configuring App Metadata for Linked Roles`).
* **App Metadata & OAuth2:** Apps can define their own role connection metadata, allowing server admins to configure linked roles for servers where the app is installed. Apps must also set up an OAuth2 flow (requesting the `role_connections.write` scope) to let users authenticate and grant the required connection information (`developers/tutorials/configuring-app-metadata-for-linked-roles.mdx > Configuring App Metadata for Linked Roles`).

## Both tools, turn 2

**Q:** Give me the .env variables needed for that tutorial, with a comment header containing today's date.

**Tools:** `get_time`, `search_discord_docs`  
**Latency:** 5.94s  
**Thread:** `linked-roles`

**A:**

```env
# 2026-12-10
DISCORD_CLIENT_ID=<your OAuth2 client Id>
DISCORD_CLIENT_SECRET=<your OAuth2 client secret>
DISCORD_TOKEN=<your bot token>
DISCORD_REDIRECT_URI=https://<your-project-name>.glitch.me/discord-oauth-callback
COOKIE_SECRET=<random generated UUID>
```

Source: `developers/tutorials/configuring-app-metadata-for-linked-roles.mdx > Running your app > Configure your app`.

## No tool

**Q:** Hi, what can you help me with?

**Tools:** _none_  
**Latency:** 2.52s  
**Thread:** `greeting`

**A:**

I can help you with questions about developing Discord Activities and working with official Discord developer tutorials and guides. 

Specifically, I can look up documentation on topics like:
* Building and setting up Discord Activities
* Networking, SDK integration, and using external resources
* Uploading, deploying, and configuring your Activity

Whenever you need help with a feature or step in a tutorial, just let me know what you're working on and I can search the official developer documentation for you!

## Summary

| Scenario | Thread | Tools called | Latency |
| --- | --- | --- | ---: |
| Docs only | `docs-csp` | search_discord_docs | 12.6s |
| Docs only | `docs-gateway` | search_discord_docs | 2.77s |
| Time only | `time` | get_time | 1.05s |
| Both tools, turn 1 | `linked-roles` | search_discord_docs | 6.4s |
| Both tools, turn 2 | `linked-roles` | get_time, search_discord_docs | 5.94s |
| No tool | `greeting` | — | 2.52s |
