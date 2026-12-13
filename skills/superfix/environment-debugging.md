# Environment Debugging Reference

## Table of Contents
1. [The Method: Diff Environments Systematically](#the-method)
2. [Environment Variables](#environment-variables)
3. [Docker & Containers](#docker--containers)
4. [CI/CD Pipeline Failures](#cicd-pipeline-failures)
5. [DNS, SSL & Networking](#dns-ssl--networking)
6. [Node/Python Version Mismatches](#language-version-mismatches)
7. [File System & Permissions](#file-system--permissions)

---

## The Method

"Works locally, fails in production" is ALWAYS an environment difference.
The bug isn't mystical — something is different between the two environments.

### The Systematic Diff

```
1. List EVERY difference between environments:
   - OS version
   - Language/runtime version
   - Environment variables
   - Installed packages/dependencies (exact versions)
   - File system permissions
   - Network access (DNS, firewall, proxy)
   - Available disk space / memory
   - Running services / ports
   - Config files
   - Timezone
   - User/permissions context

2. Test each difference one at a time

3. The difference that makes it fail = root cause
```

### Quick Wins: Check These First

```
80% of "works locally, fails in production" bugs are caused by:
1. Missing or wrong environment variable     (40%)
2. Different dependency version              (20%)
3. File/directory doesn't exist or wrong perms (10%)
4. Network access blocked (firewall, DNS)     (10%)
```

---

## Environment Variables

### Debugging Missing/Wrong Env Vars

```bash
# List all env vars in production
printenv | sort

# Check specific variable
echo "API_KEY is: ${API_KEY:+SET}${API_KEY:-UNSET}"

# Common trap: variable exists but is empty
echo "Value: '${API_KEY}'"  # Quotes show empty strings

# Check .env file is loaded
cat .env 2>/dev/null || echo ".env file not found"
```

### Common Env Var Failures

```
Problem: .env file not deployed
Symptom: All env-dependent features fail
Fix:     Use platform's env var management (not .env in production)

Problem: Wrong env loaded (staging values in prod)
Symptom: Connects to wrong database, wrong API keys
Fix:     Verify NODE_ENV / ENVIRONMENT value, check which config loads

Problem: Trailing whitespace or newline in env var
Symptom: "Invalid API key" despite looking correct
Fix:     Trim values: API_KEY=$(echo "$API_KEY" | tr -d '[:space:]')

Problem: Special characters not escaped
Symptom: Variable truncated at special char
Fix:     Quote values in shell, use raw strings in config

Problem: Variable set in .bashrc but not in systemd/Docker
Symptom: Works in SSH, fails in service
Fix:     Set env vars in the service config, not shell profile
```

### Env Var Debugging Checklist

```
- [ ] Is the variable defined? (not just assumed)
- [ ] Is the value correct? (not empty, not from wrong environment)
- [ ] Is it available to the process? (not just the shell)
- [ ] Is the format correct? (no trailing whitespace/newline)
- [ ] Do special characters need escaping?
- [ ] Is it a secret that should come from a vault/secret manager?
```

---

## Docker & Containers

### "Works in Docker Locally, Fails in Cloud"

```
Differences to check:
1. Base image version (local: cached old image, cloud: pulls latest)
2. Build args / env vars differ between local and CI build
3. Multi-stage build: files not copied to final stage
4. Volume mounts: local mounts code, production uses baked image
5. Network: local uses bridge, production uses overlay/service mesh
6. Memory/CPU limits: production has resource constraints
7. File system: local may be case-insensitive (macOS), prod is case-sensitive (Linux)
```

### Docker Debugging Commands

```bash
# Check what's actually inside the running container
docker exec -it <container> sh

# Check env vars in container
docker exec <container> env | sort

# Check files exist
docker exec <container> ls -la /app/

# Check logs
docker logs <container> --tail 100

# Check resource usage
docker stats <container>

# Check network
docker exec <container> curl -v https://api.example.com

# Inspect image layers
docker history <image>
```

### Common Docker Failures

```
"File not found" in container:
→ Check COPY/ADD in Dockerfile, check .dockerignore

"Permission denied":
→ Container runs as non-root, file owned by root
→ Add: RUN chown -R appuser:appuser /app

"Cannot connect to database":
→ Using localhost? In Docker, localhost is the container, not the host
→ Use the service name (docker-compose) or host.docker.internal

"Module not found":
→ node_modules built on different platform (Mac → Linux)
→ Add node_modules to .dockerignore, run npm install in Dockerfile

"Out of memory":
→ Container memory limit too low
→ Check: docker inspect <container> | grep Memory
```

---

## CI/CD Pipeline Failures

### "Tests Pass Locally, Fail in CI"

```
Common causes:
1. Different Node/Python/language version
2. Missing system dependencies (native modules, fonts, browsers)
3. No access to env vars / secrets
4. Different timezone (CI is usually UTC)
5. No persistent state between runs (temp files gone)
6. Different OS (dev on Mac, CI on Linux — case sensitivity!)
7. Parallel test execution (tests interfere with each other)
8. Network restrictions (CI can't reach external APIs)
```

### CI Debugging Approach

```
1. Check the exact error in CI logs (don't assume it's the same as local)
2. Compare runtime versions: node --version, python --version
3. Compare installed dependencies: npm list, pip list
4. Check for missing system packages
5. Check env vars/secrets are configured
6. Try reproducing locally with CI environment:
   docker run -it <ci-image> bash
   # Then run the same commands manually
```

### Secrets in CI

```
Common failures:
- Secret not configured in CI platform → Check settings panel
- Secret name wrong (case-sensitive!) → Copy-paste from working config
- Secret has wrong value → Re-create from source of truth
- Secret not available to PR builds (security restriction)
- Secret exposed in logs → Mask it, or it gets invalidated
```

---

## DNS, SSL & Networking

### DNS Issues

```
Symptom: "ENOTFOUND", "getaddrinfo ENOTFOUND", name resolution failure
Debug:
  nslookup domain.com
  dig domain.com
  cat /etc/resolv.conf

Common causes:
- DNS not configured in container/VM
- Custom domain not propagated (TTL not expired)
- Internal DNS name used from external network
- Split-horizon DNS: different results from different networks
```

### SSL/TLS Issues

```
Symptom: "UNABLE_TO_VERIFY_LEAF_SIGNATURE", "self signed certificate",
         "certificate has expired", SSL handshake failure

Debug:
  openssl s_client -connect domain.com:443 -servername domain.com
  # Check: certificate dates, chain completeness, issuer

Common causes:
- Certificate expired → Renew it, set up auto-renewal
- Self-signed cert → Install CA cert, or set NODE_TLS_REJECT_UNAUTHORIZED=0 (dev only!)
- Intermediate cert missing → Include full certificate chain
- Wrong certificate for domain → Check Subject Alternative Names
- CA not trusted → Install CA cert in system trust store
```

### Firewall & Network

```
Symptom: "ECONNREFUSED", "ETIMEDOUT", connection hangs

Debug:
  curl -v https://target-service:port    # Test connectivity
  telnet target-host port                 # Test port access
  traceroute target-host                  # Trace network path

Common causes:
- Security group / firewall blocking port
- Service not listening on expected port
- VPN required but not connected
- Outbound traffic blocked (corporate proxy)
- Container network isolation
```

---

## Language Version Mismatches

### Node.js

```
Common version-related failures:
- "SyntaxError: Unexpected token ?." → Node < 14 (optional chaining)
- "SyntaxError: Cannot use import" → Node < 13 or missing "type": "module"
- "fetch is not defined" → Node < 18 (global fetch)
- "structuredClone is not defined" → Node < 17
- Native module crashes → Compiled for different platform/version

Fix:
- Use .nvmrc or engines in package.json to pin version
- Use nvm to switch: nvm use 20
- Check: node --version in both environments
```

### Python

```
Common version-related failures:
- "SyntaxError: f-string" → Python < 3.6
- "match/case syntax error" → Python < 3.10
- "ModuleNotFoundError" → Different virtual env, missing install
- Type hint failures → Python < 3.9 for built-in generics

Fix:
- Use .python-version or pyproject.toml to pin version
- Check: python --version in both environments
- Check: which python (correct virtual env?)
```

---

## File System & Permissions

### Common File System Bugs

```
Case sensitivity:
  macOS/Windows: "File.txt" == "file.txt" (case-insensitive)
  Linux:         "File.txt" != "file.txt" (case-sensitive)
  Impact:        import './Utils' works on Mac, fails on Linux
  Fix:           Always use exact case in imports and paths

Line endings:
  Windows: CRLF (\r\n)
  Linux:   LF (\n)
  Impact:  Shell scripts fail with "\r: command not found"
  Fix:     Configure git: git config core.autocrlf input

Permissions:
  Local dev:    You're the owner, everything is rwx
  Production:   App runs as limited user, may lack permissions
  Fix:          Check and set proper file permissions (chmod)

Path separators:
  Windows: C:\Users\name\file.txt
  Linux:   /home/name/file.txt
  Fix:     Use path.join() / os.path.join(), never hardcode separators

Temp files:
  Local:  /tmp persists between runs
  CI/Docker: /tmp may be cleared between steps/layers
  Fix:     Don't rely on temp files persisting
```

### Quick File System Debug Commands

```bash
# Check file exists and permissions
ls -la /path/to/file

# Check disk space
df -h

# Find files by name (case-insensitive)
find / -iname "filename" 2>/dev/null

# Check who owns what
stat /path/to/file

# Check available inodes (rare but painful)
df -i
```
