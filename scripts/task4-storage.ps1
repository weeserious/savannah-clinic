$ErrorActionPreference = "Stop"
$Region = "af-south-1"
$Account = aws sts get-caller-identity --query Account --output text
$Bucket = "sav-assets-$Account"

aws s3api create-bucket --bucket $Bucket --region $Region `
  --create-bucket-configuration LocationConstraint=$Region

aws s3api put-public-access-block --bucket $Bucket `
  --public-access-block-configuration "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

aws s3api put-bucket-versioning --bucket $Bucket `
  --versioning-configuration Status=Enabled

@"
{
  "Version": "2012-10-17",
  "Statement": [{
    "Sid": "DenyInsecureTransport",
    "Effect": "Deny",
    "Principal": "*",
    "Action": "s3:*",
    "Resource": ["arn:aws:s3:::${Bucket}", "arn:aws:s3:::${Bucket}/*"],
    "Condition": { "Bool": { "aws:SecureTransport": "false" } }
  }]
}
"@ | Set-Content -Encoding ascii policy.json
aws s3api put-bucket-policy --bucket $Bucket --policy file://policy.json
Remove-Item policy.json

"hello from task 4 $(Get-Date -Format s)" | Set-Content -Encoding ascii hello.txt
aws s3 cp hello.txt "s3://$Bucket/docs/hello.txt"
aws s3 ls "s3://$Bucket/docs/"

aws s3 cp "s3://$Bucket/docs/hello.txt" hello-downloaded.txt
if ((Get-FileHash hello.txt).Hash -eq (Get-FileHash hello-downloaded.txt).Hash) { "round trip ok" }

$Url = "https://$Bucket.s3.$Region.amazonaws.com/docs/hello.txt"
"Anonymous request (expect 403):"
curl.exe -s -o NUL -w "%{http_code}`n" $Url
"Presigned link, valid 5 minutes (expect 200):"
$Signed = aws s3 presign "s3://$Bucket/docs/hello.txt" --expires-in 300 --region $Region
curl.exe -s -o NUL -w "%{http_code}`n" $Signed

Remove-Item hello.txt, hello-downloaded.txt