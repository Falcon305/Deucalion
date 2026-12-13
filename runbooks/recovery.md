# Verify checkout recovery

After the sandbox change, check two consecutive 30-second windows. Each window needs at least 50 requests and an error rate below 1%. A window with insufficient traffic resets the streak.

An execution receipt confirms the sandbox change was applied. It does not establish recovery. If six windows pass without a qualifying pair, investigate the remaining failures.
