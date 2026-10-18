# IAM for api-server deploy

`scripts/deploy-aws.ps1` creates:

- CloudFormation stack `api-server-app`
- Lambda execution role `mitigate-api-server-test-lambda` (name kept on the existing `mitigate-*` allow list)
- DynamoDB table `api-server-test-fixtures`

`James_Dev` already has a Mitigate deploy policy that can create `mitigate-*` roles. It does **not** include DynamoDB. Attach an extra statement (or a small extra policy) before the first deploy:

```json
{
  "Sid": "ApiServerDynamoDb",
  "Effect": "Allow",
  "Action": [
    "dynamodb:CreateTable",
    "dynamodb:DeleteTable",
    "dynamodb:DescribeTable",
    "dynamodb:DescribeTimeToLive",
    "dynamodb:UpdateTable",
    "dynamodb:TagResource",
    "dynamodb:UntagResource",
    "dynamodb:ListTagsOfResource",
    "dynamodb:PutItem",
    "dynamodb:UpdateItem",
    "dynamodb:DeleteItem",
    "dynamodb:BatchWriteItem",
    "dynamodb:Query",
    "dynamodb:GetItem"
  ],
  "Resource": "arn:aws:dynamodb:ap-southeast-2:810393088923:table/api-server-*"
}
```

Also allow `iam:CreateRole` / `iam:PassRole` on `arn:aws:iam::810393088923:role/mitigate-api-server-*` (already covered if `mitigate-*` is allowed).

Do not put access keys in this repository.
