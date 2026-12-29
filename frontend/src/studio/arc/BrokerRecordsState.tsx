import {ArcReadState} from './ArcReadState';

/** Presentation of a broker collection read; the caller keeps its query and actions. */
export function brokerRecords(read:{data?:unknown;error?:unknown}) {
 const status=(read.error as {status?:number}|null)?.status;
 const denied=status===401||status===403;
 return {denied,records:!denied&&Array.isArray(read.data)?read.data:null};
}

export function BrokerRecordsState({read,label,emptyText}:{read:{data?:unknown;error?:unknown;isLoading?:boolean;isFetching?:boolean;refetch:()=>unknown};label:string;emptyText:string}) {
 const {denied,records}=brokerRecords(read);
 if(denied)return <ArcReadState label={label} error={{status:403}} detail={`You don’t have access to ${label.toLowerCase()}.`}/>;
 if(read.isLoading)return <ArcReadState label={label} pending/>;
 if(read.error||records===null)return <ArcReadState label={label} error={read.error} detail={records?'Showing saved records. They may be out of date.':'No data received.'} retry={read.refetch} busy={read.isFetching}/>;
 if(!records.length)return <p className="su-broker-empty" role="status">{emptyText}</p>;
 return null;
}
