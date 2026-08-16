import { defineConfig } from 'orval'

export default defineConfig({
  mes: {
    input: {
      target: 'http://backend:8000/api/openapi.json',
    },
    output: {
      target: 'src/lib/api/generated/endpoints.ts',
      schemas: 'src/lib/api/generated/types.ts',
      client: 'react-query',
      override: {
        mutator: {
          path: './src/lib/api/fetcher.ts',
          name: 'customFetch',
        },
        query: {
          useQuery: true,
          useMutation: true,
        },
      },
    },
  },
})
