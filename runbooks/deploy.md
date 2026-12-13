# Deployment regression

Compare the deployed SHA with the commit that was active when the alert opened. A GitHub deployment request records intent. Check the deployment status separately before interpreting rollout timing.

A regression confined to the new build is stronger evidence than a recent commit. Compare failures on the previous version and check for a shared upstream dependency.
