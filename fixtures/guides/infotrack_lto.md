# LTO (Land Title Office) API

Plain-English calls for `infotrack_lto.json`. Each operation below has 10 contrived rows plus one fallback row.

Local base URL: `http://127.0.0.1:8010`

After deploy, use the API Gateway base URL with the same path and query string. DynamoDB stores these rows and the Lambda chooses one the same way the local server does.

## How a call picks a row

The mock compares path values such as `{orderId}`, the query string, and the top-level JSON fields on a POST. Booleans and nested objects are not compared. The row whose stored values all equal the call wins. Empty `path_params`, `query`, and `request` is the fallback (`scenario` `default`). A call that matches none of the samples still returns that fallback, with `clientReference` `FALLBACK` where the response has that field.

In Postman, set the body type to raw JSON. A browser can only send GET.

Re-running the template generator replaces this file and the CSV.

## Start here

GET in a browser: `http://127.0.0.1:8010/v3/api/files/307121`

POST in Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=NSW`

```json
{
  "clientReference": "AT30121",
  "parentOrderId": 8001,
  "retailerReference": "RET30121",
  "titleReference": "1861/1000001",
  "titleType": "CertificateOfTitle"
}
```

## GET /v3/api/files/{orderId}

Download the files associated with an Order Id as a single pdf

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/files/307121`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307121.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/files/307122`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307122.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/files/307123`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307123.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/files/307124`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307124.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/files/307125`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307125.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/files/307126`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307126.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/files/307127`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307127.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/files/307128`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307128.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/files/307129`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307129.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/files/307130`

The live operation returns a file. This mock returns JSON.

Response markers: orderId=307130.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/internal/packagefree/titles

Orders package free title search by title reference

Users can request a title search via property identifier details e.g. volume folio or title reference. User are required to provide a state where the property is located.

Query string: `state`.
JSON fields that select the row: `retailerReference`, `parentOrderId`, `titleType`, `titleReference`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "parentOrderId": 8001,
  "retailerReference": "RET30121",
  "titleReference": "1861/1000001",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "parentOrderId": 8002,
  "retailerReference": "RET30122",
  "titleReference": "1862/1000002",
  "titleType": "CrownLease"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "parentOrderId": 8003,
  "retailerReference": "RET30123",
  "titleReference": "1863/1000003",
  "titleType": "CrownRecord"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "parentOrderId": 8004,
  "retailerReference": "RET30124",
  "titleReference": "1864/1000004",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "parentOrderId": 8005,
  "retailerReference": "RET30125",
  "titleReference": "1865/1000005",
  "titleType": "CrownLease"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "parentOrderId": 8006,
  "retailerReference": "RET30126",
  "titleReference": "1866/1000006",
  "titleType": "CrownRecord"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "parentOrderId": 8007,
  "retailerReference": "RET30127",
  "titleReference": "1867/1000007",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "parentOrderId": 8008,
  "retailerReference": "RET30128",
  "titleReference": "1868/1000008",
  "titleType": "CrownLease"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "parentOrderId": 8009,
  "retailerReference": "RET30129",
  "titleReference": "1869/1000009",
  "titleType": "CrownRecord"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "parentOrderId": 8010,
  "retailerReference": "RET30130",
  "titleReference": "1870/1000010",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/internal/packagefree/titles/address

Query string: `state`.
JSON fields that select the row: `retailerReference`, `parentOrderId`, `unitFlatShopNumber`, `streetName`, `streetType`, `propertyName`, `suburb`, `postCode`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "parentOrderId": 8001,
  "postCode": "2000",
  "propertyName": "Property 1",
  "retailerReference": "RET30121",
  "streetName": "Kent",
  "streetType": "Street",
  "suburb": "Sydney",
  "unitFlatShopNumber": "1"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "parentOrderId": 8002,
  "postCode": "3000",
  "propertyName": "Property 2",
  "retailerReference": "RET30122",
  "streetName": "George",
  "streetType": "Road",
  "suburb": "Melbourne",
  "unitFlatShopNumber": "2"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "parentOrderId": 8003,
  "postCode": "4000",
  "propertyName": "Property 3",
  "retailerReference": "RET30123",
  "streetName": "Collins",
  "streetType": "Avenue",
  "suburb": "Brisbane",
  "unitFlatShopNumber": "3"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "parentOrderId": 8004,
  "postCode": "6000",
  "propertyName": "Property 4",
  "retailerReference": "RET30124",
  "streetName": "Queen",
  "streetType": "Parade",
  "suburb": "Perth",
  "unitFlatShopNumber": "4"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "parentOrderId": 8005,
  "postCode": "5000",
  "propertyName": "Property 5",
  "retailerReference": "RET30125",
  "streetName": "King",
  "streetType": "Lane",
  "suburb": "Adelaide",
  "unitFlatShopNumber": "5"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "parentOrderId": 8006,
  "postCode": "7000",
  "propertyName": "Property 6",
  "retailerReference": "RET30126",
  "streetName": "Elizabeth",
  "streetType": "Drive",
  "suburb": "Hobart",
  "unitFlatShopNumber": "6"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "parentOrderId": 8007,
  "postCode": "0800",
  "propertyName": "Property 7",
  "retailerReference": "RET30127",
  "streetName": "Bourke",
  "streetType": "Place",
  "suburb": "Darwin",
  "unitFlatShopNumber": "7"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "parentOrderId": 8008,
  "postCode": "2600",
  "propertyName": "Property 8",
  "retailerReference": "RET30128",
  "streetName": "Pitt",
  "streetType": "Court",
  "suburb": "Canberra",
  "unitFlatShopNumber": "8"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "parentOrderId": 8009,
  "postCode": "2150",
  "propertyName": "Property 9",
  "retailerReference": "RET30129",
  "streetName": "Murray",
  "streetType": "Way",
  "suburb": "Parramatta",
  "unitFlatShopNumber": "9"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "parentOrderId": 8010,
  "postCode": "3220",
  "propertyName": "Property 10",
  "retailerReference": "RET30130",
  "streetName": "Macquarie",
  "streetType": "Crescent",
  "suburb": "Geelong",
  "unitFlatShopNumber": "10"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/internal/packagefree/titles/ownername

Orders package free owner name search by name

Users can request an owner name search via person or company name details. Users are required to provide a state where the property is located.

Query string: `state`.
JSON fields that select the row: `retailerReference`, `parentOrderId`, `firstName`, `middleName`, `lastName`, `companyName`, `nameType`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "companyName": "Example Holdings 1 Pty Ltd",
  "firstName": "Alex",
  "lastName": "Nguyen",
  "middleName": "Anne",
  "nameType": "Person",
  "parentOrderId": 8001,
  "retailerReference": "RET30121"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "companyName": "Example Holdings 2 Pty Ltd",
  "firstName": "Blake",
  "lastName": "Singh",
  "middleName": "Anne",
  "nameType": "Company",
  "parentOrderId": 8002,
  "retailerReference": "RET30122"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "companyName": "Example Holdings 3 Pty Ltd",
  "firstName": "Casey",
  "lastName": "Wilson",
  "middleName": "Anne",
  "nameType": "Person",
  "parentOrderId": 8003,
  "retailerReference": "RET30123"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "companyName": "Example Holdings 4 Pty Ltd",
  "firstName": "Drew",
  "lastName": "Brown",
  "middleName": "Anne",
  "nameType": "Company",
  "parentOrderId": 8004,
  "retailerReference": "RET30124"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "companyName": "Example Holdings 5 Pty Ltd",
  "firstName": "Eden",
  "lastName": "Taylor",
  "middleName": "Anne",
  "nameType": "Person",
  "parentOrderId": 8005,
  "retailerReference": "RET30125"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "companyName": "Example Holdings 6 Pty Ltd",
  "firstName": "Frankie",
  "lastName": "Martin",
  "middleName": "Anne",
  "nameType": "Company",
  "parentOrderId": 8006,
  "retailerReference": "RET30126"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "companyName": "Example Holdings 7 Pty Ltd",
  "firstName": "Gray",
  "lastName": "Clark",
  "middleName": "Anne",
  "nameType": "Person",
  "parentOrderId": 8007,
  "retailerReference": "RET30127"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "companyName": "Example Holdings 8 Pty Ltd",
  "firstName": "Harper",
  "lastName": "Walker",
  "middleName": "Anne",
  "nameType": "Company",
  "parentOrderId": 8008,
  "retailerReference": "RET30128"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "companyName": "Example Holdings 9 Pty Ltd",
  "firstName": "Indigo",
  "lastName": "Young",
  "middleName": "Anne",
  "nameType": "Person",
  "parentOrderId": 8009,
  "retailerReference": "RET30129"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "companyName": "Example Holdings 10 Pty Ltd",
  "firstName": "Jules",
  "lastName": "King",
  "middleName": "Anne",
  "nameType": "Company",
  "parentOrderId": 8010,
  "retailerReference": "RET30130"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/internal/packagefree/titles/{orderId}

Gets a parsed title order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/internal/packagefree/titles/address/{orderId}

Gets a parsed title address order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/address/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/internal/packagefree/titles/ownername/{orderId}

Gets a parsed title owner name order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/titles/ownername/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/internal/packagefree/documents

Orders package free document search by reference

Users can request documents by reference and type. Users are required to provide the state where the document is from.

Query string: `state`.
JSON fields that select the row: `retailerReference`, `parentOrderId`, `type`, `documentReference`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "documentReference": "DOC3001",
  "parentOrderId": 8001,
  "retailerReference": "RET30121",
  "type": "type-1"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "documentReference": "DOC3002",
  "parentOrderId": 8002,
  "retailerReference": "RET30122",
  "type": "type-2"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "documentReference": "DOC3003",
  "parentOrderId": 8003,
  "retailerReference": "RET30123",
  "type": "type-3"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "documentReference": "DOC3004",
  "parentOrderId": 8004,
  "retailerReference": "RET30124",
  "type": "type-4"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "documentReference": "DOC3005",
  "parentOrderId": 8005,
  "retailerReference": "RET30125",
  "type": "type-5"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "documentReference": "DOC3006",
  "parentOrderId": 8006,
  "retailerReference": "RET30126",
  "type": "type-6"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "documentReference": "DOC3007",
  "parentOrderId": 8007,
  "retailerReference": "RET30127",
  "type": "type-7"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "documentReference": "DOC3008",
  "parentOrderId": 8008,
  "retailerReference": "RET30128",
  "type": "type-8"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "documentReference": "DOC3009",
  "parentOrderId": 8009,
  "retailerReference": "RET30129",
  "type": "type-9"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/internal/packagefree/documents?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "documentReference": "DOC3010",
  "parentOrderId": 8010,
  "retailerReference": "RET30130",
  "type": "type-10"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/internal/packagefree/documents/{orderId}

Gets a package free document order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/internal/packagefree/documents/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/national/documents

Order document by reference

Users can request documents by reference and type. Users are required to provide the state where the document is from.

Query string: `state`.
JSON fields that select the row: `type`, `documentReference`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "documentReference": "DOC3001",
  "type": "type-1"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "documentReference": "DOC3002",
  "type": "type-2"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "documentReference": "DOC3003",
  "type": "type-3"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "documentReference": "DOC3004",
  "type": "type-4"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "documentReference": "DOC3005",
  "type": "type-5"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "documentReference": "DOC3006",
  "type": "type-6"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "documentReference": "DOC3007",
  "type": "type-7"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "documentReference": "DOC3008",
  "type": "type-8"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "documentReference": "DOC3009",
  "type": "type-9"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/national/documents?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "documentReference": "DOC3010",
  "type": "type-10"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/national/documents/{orderId}

Gets a document order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/national/documents/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/national/titles

Orders title search by title reference

Users can request a title search via property identifier details e.g. volume folio or title reference. User are required to provide a state where the property is located.

Query string: `state`.
JSON fields that select the row: `titleType`, `titleReference`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "titleReference": "1861/1000001",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "titleReference": "1862/1000002",
  "titleType": "CrownLease"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "titleReference": "1863/1000003",
  "titleType": "CrownRecord"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "titleReference": "1864/1000004",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "titleReference": "1865/1000005",
  "titleType": "CrownLease"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "titleReference": "1866/1000006",
  "titleType": "CrownRecord"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "titleReference": "1867/1000007",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "titleReference": "1868/1000008",
  "titleType": "CrownLease"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "titleReference": "1869/1000009",
  "titleType": "CrownRecord"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "titleReference": "1870/1000010",
  "titleType": "CertificateOfTitle"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/national/titles/titlealert

Orders title alerts by title reference

Users can request title alerts via property identifier details e.g. volume folio or title reference. The title alerts will generate a notification whenever any change is identified in the title User are required to provide a state where the property is located.

Query string: `state`.
JSON fields that select the row: `titleReference`, `subscriptionPeriod`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "subscriptionPeriod": "ThreeMonth",
  "titleReference": "1861/1000001"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "subscriptionPeriod": "SixMonth",
  "titleReference": "1862/1000002"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "subscriptionPeriod": "TwelveMonth",
  "titleReference": "1863/1000003"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "subscriptionPeriod": "ThreeMonth",
  "titleReference": "1864/1000004"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "subscriptionPeriod": "SixMonth",
  "titleReference": "1865/1000005"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "subscriptionPeriod": "TwelveMonth",
  "titleReference": "1866/1000006"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "subscriptionPeriod": "ThreeMonth",
  "titleReference": "1867/1000007"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "subscriptionPeriod": "SixMonth",
  "titleReference": "1868/1000008"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "subscriptionPeriod": "TwelveMonth",
  "titleReference": "1869/1000009"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titlealert?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "subscriptionPeriod": "ThreeMonth",
  "titleReference": "1870/1000010"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/national/titles/titlealert/{orderId}

Gets a Title Alert order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titlealert/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/national/titles/address

Lookup title search by street address

Users can search for a property by the street address. If only one result is found, this end point provides functionality to automatically order the relevant title search. If multiple results are found, InfoTrack will return a list for the user to make a selection.

Query string: `state`.
JSON fields that select the row: `unitFlatShopNumber`, `streetName`, `streetType`, `propertyName`, `suburb`, `postCode`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "postCode": "2000",
  "propertyName": "Property 1",
  "streetName": "Kent",
  "streetType": "Street",
  "suburb": "Sydney",
  "unitFlatShopNumber": "1"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "postCode": "3000",
  "propertyName": "Property 2",
  "streetName": "George",
  "streetType": "Road",
  "suburb": "Melbourne",
  "unitFlatShopNumber": "2"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "postCode": "4000",
  "propertyName": "Property 3",
  "streetName": "Collins",
  "streetType": "Avenue",
  "suburb": "Brisbane",
  "unitFlatShopNumber": "3"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "postCode": "6000",
  "propertyName": "Property 4",
  "streetName": "Queen",
  "streetType": "Parade",
  "suburb": "Perth",
  "unitFlatShopNumber": "4"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "postCode": "5000",
  "propertyName": "Property 5",
  "streetName": "King",
  "streetType": "Lane",
  "suburb": "Adelaide",
  "unitFlatShopNumber": "5"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "postCode": "7000",
  "propertyName": "Property 6",
  "streetName": "Elizabeth",
  "streetType": "Drive",
  "suburb": "Hobart",
  "unitFlatShopNumber": "6"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "postCode": "0800",
  "propertyName": "Property 7",
  "streetName": "Bourke",
  "streetType": "Place",
  "suburb": "Darwin",
  "unitFlatShopNumber": "7"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "postCode": "2600",
  "propertyName": "Property 8",
  "streetName": "Pitt",
  "streetType": "Court",
  "suburb": "Canberra",
  "unitFlatShopNumber": "8"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "postCode": "2150",
  "propertyName": "Property 9",
  "streetName": "Murray",
  "streetType": "Way",
  "suburb": "Parramatta",
  "unitFlatShopNumber": "9"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/address?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "postCode": "3220",
  "propertyName": "Property 10",
  "streetName": "Macquarie",
  "streetType": "Crescent",
  "suburb": "Geelong",
  "unitFlatShopNumber": "10"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/national/titles/ownername

Lookup title search by owner name

Users can request a title search via the owner name details. If only one result is found, this end point will order the relevant title search. If multiple results are found, InfoTrack will return a list for the user to make a selection.

Query string: `state`.
JSON fields that select the row: `firstName`, `middleName`, `lastName`, `companyName`, `nameType`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "companyName": "Example Holdings 1 Pty Ltd",
  "firstName": "Alex",
  "lastName": "Nguyen",
  "middleName": "Anne",
  "nameType": "Person"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "companyName": "Example Holdings 2 Pty Ltd",
  "firstName": "Blake",
  "lastName": "Singh",
  "middleName": "Anne",
  "nameType": "Company"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "companyName": "Example Holdings 3 Pty Ltd",
  "firstName": "Casey",
  "lastName": "Wilson",
  "middleName": "Anne",
  "nameType": "Person"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=WA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "companyName": "Example Holdings 4 Pty Ltd",
  "firstName": "Drew",
  "lastName": "Brown",
  "middleName": "Anne",
  "nameType": "Company"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "companyName": "Example Holdings 5 Pty Ltd",
  "firstName": "Eden",
  "lastName": "Taylor",
  "middleName": "Anne",
  "nameType": "Person"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=TAS`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "companyName": "Example Holdings 6 Pty Ltd",
  "firstName": "Frankie",
  "lastName": "Martin",
  "middleName": "Anne",
  "nameType": "Company"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=NT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "companyName": "Example Holdings 7 Pty Ltd",
  "firstName": "Gray",
  "lastName": "Clark",
  "middleName": "Anne",
  "nameType": "Person"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=ACT`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "companyName": "Example Holdings 8 Pty Ltd",
  "firstName": "Harper",
  "lastName": "Walker",
  "middleName": "Anne",
  "nameType": "Company"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=NSW`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "companyName": "Example Holdings 9 Pty Ltd",
  "firstName": "Indigo",
  "lastName": "Young",
  "middleName": "Anne",
  "nameType": "Person"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/ownername?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "companyName": "Example Holdings 10 Pty Ltd",
  "firstName": "Jules",
  "lastName": "King",
  "middleName": "Anne",
  "nameType": "Company"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/national/titles/lotplan

Lookup title search by lot plan

Users can search for a property by the lot plan. If only one result is found, this end point provides functionality to automatically order the relevant title search. If multiple results are found, InfoTrack will return a list for the user to make a selection.

Query string: `state`.
JSON fields that select the row: `planType`, `lotPlan`, `titleReference`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30121",
  "lotPlan": "LP101",
  "planType": "DepositedPlan",
  "titleReference": "1861/1000001"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30122",
  "lotPlan": "LP102",
  "planType": "CommunityPlan",
  "titleReference": "1862/1000002"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30123",
  "lotPlan": "LP103",
  "planType": "StrataPlan",
  "titleReference": "1863/1000003"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30124",
  "lotPlan": "LP104",
  "planType": "FiledPlan",
  "titleReference": "1864/1000004"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30125",
  "lotPlan": "LP105",
  "planType": "HundredPlan",
  "titleReference": "1865/1000005"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30126",
  "lotPlan": "LP106",
  "planType": "RoadPlan",
  "titleReference": "1866/1000006"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30127",
  "lotPlan": "LP107",
  "planType": "TownshipPlan",
  "titleReference": "1867/1000007"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=QLD`

Body type: raw JSON.

```json
{
  "clientReference": "AT30128",
  "lotPlan": "LP108",
  "planType": "GeneralRegistryOfficeDivisonPlan",
  "titleReference": "1868/1000008"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=SA`

Body type: raw JSON.

```json
{
  "clientReference": "AT30129",
  "lotPlan": "LP109",
  "planType": "DepositedPlan",
  "titleReference": "1869/1000009"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/lotplan?state=VIC`

Body type: raw JSON.

```json
{
  "clientReference": "AT30130",
  "lotPlan": "LP110",
  "planType": "CommunityPlan",
  "titleReference": "1870/1000010"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/national/titles/lotplan/{orderId}

Gets a Lot Plan order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/national/titles/lotplan/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## POST /v3/api/national/titles/titledivision

Lookup title search by title division

Users can request a title search via the title division details. If only one result is found, this end point will order the relevant title search. If multiple results are found, InfoTrack will return a list for the user to make a selection.

Query string: `state`.
JSON fields that select the row: `division`, `section`, `block`, `unit`, `clientReference`.

### sample-01

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "1",
  "clientReference": "AT30121",
  "division": "1",
  "section": "1",
  "unit": "1"
}
```

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "2",
  "clientReference": "AT30122",
  "division": "2",
  "section": "2",
  "unit": "2"
}
```

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "3",
  "clientReference": "AT30123",
  "division": "3",
  "section": "3",
  "unit": "3"
}
```

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "4",
  "clientReference": "AT30124",
  "division": "4",
  "section": "4",
  "unit": "4"
}
```

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "5",
  "clientReference": "AT30125",
  "division": "5",
  "section": "5",
  "unit": "5"
}
```

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "6",
  "clientReference": "AT30126",
  "division": "6",
  "section": "6",
  "unit": "6"
}
```

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "7",
  "clientReference": "AT30127",
  "division": "7",
  "section": "7",
  "unit": "7"
}
```

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "8",
  "clientReference": "AT30128",
  "division": "8",
  "section": "8",
  "unit": "8"
}
```

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "9",
  "clientReference": "AT30129",
  "division": "9",
  "section": "9",
  "unit": "9"
}
```

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Postman: `POST http://127.0.0.1:8010/v3/api/national/titles/titledivision?state=ACT`

Body type: raw JSON.

```json
{
  "block": "10",
  "clientReference": "AT30130",
  "division": "10",
  "section": "10",
  "unit": "10"
}
```

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/national/titles/titledivision/{orderId}

Gets a title division search response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/national/titles/titledivision/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/national/titles/{orderId}

Gets a title order response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/national/titles/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/national/titles/address/{orderId}

Gets an address lookup response

This end point returns the result of address search by order id

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/national/titles/address/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).

## GET /v3/api/national/titles/ownername/{orderId}

Gets an owner name search response

Path values: `orderId`.

### sample-01

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307121`

Response markers: orderId=307121, clientReference=AT30121, status=NotOrdered.

### sample-02

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307122`

Response markers: orderId=307122, clientReference=AT30122, status=Waiting.

### sample-03

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307123`

Response markers: orderId=307123, clientReference=AT30123, status=Pending.

### sample-04

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307124`

Response markers: orderId=307124, clientReference=AT30124, status=Complete.

### sample-05

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307125`

Response markers: orderId=307125, clientReference=AT30125, status=Error.

### sample-06

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307126`

Response markers: orderId=307126, clientReference=AT30126, status=NotOrdered.

### sample-07

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307127`

Response markers: orderId=307127, clientReference=AT30127, status=Waiting.

### sample-08

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307128`

Response markers: orderId=307128, clientReference=AT30128, status=Pending.

### sample-09

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307129`

Response markers: orderId=307129, clientReference=AT30129, status=Complete.

### sample-10

Browser: `http://127.0.0.1:8010/v3/api/national/titles/ownername/307130`

Response markers: orderId=307130, clientReference=AT30130, status=Error.

Any other values return the fallback row (`scenario` `default`).
