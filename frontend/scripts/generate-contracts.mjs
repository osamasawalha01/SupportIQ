import { createClient } from '@hey-api/openapi-ts'

await createClient(
  ['evidence', 'dashboard'].map((service) => ({
    input: `.contracts/${service}.json`,
    output: { path: `src/api/generated/${service}`, indexFile: false },
    plugins: ['@hey-api/typescript'],
    telemetry: false,
  })),
)
