@description('Existing Foundry account that owns the Algebra 2 project.')
param accountName string

@minValue(1)
param capacity int = 10

resource foundry 'Microsoft.CognitiveServices/accounts@2025-06-01' existing = {
  name: accountName
}

resource optimizerModel 'Microsoft.CognitiveServices/accounts/deployments@2025-06-01' = {
  parent: foundry
  name: 'GPT-5.4'
  sku: {
    name: 'GlobalStandard'
    capacity: capacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: 'gpt-5.4'
      version: '2026-03-05'
    }
    versionUpgradeOption: 'OnceCurrentVersionExpired'
  }
}

output optimizerModelDeploymentName string = optimizerModel.name
