#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef uint32_t digit; typedef uint64_t twodigits; typedef ptrdiff_t S;
#define SH 30
#define M ((digit)((1u<<30)-1))
#define NI __attribute__((noinline))
#define MIN(a,b) ((a)<(b)?(a):(b))
NI void sq_old(digit*z,const digit*a,S n){
    memset(z,0,2*n*sizeof(digit)); const digit*paend=a+n;
    for(S i=0;i<n;i++){ twodigits carry,f=a[i]; digit*pz=z+(i<<1); const digit*pa=a+i+1;
        carry=*pz+f*f; *pz++=(digit)(carry&M); carry>>=SH; f<<=1;
        while(pa<paend){carry+=*pz+*pa++*f; *pz++=(digit)(carry&M); carry>>=SH;}
        if(carry){carry+=*pz;*pz=(digit)(carry&M);carry>>=SH; if(carry)pz[1]=(digit)carry;} } }
#define COLS 16
#define ROWS 15
static inline void addtile(digit*pz,const uint64_t*acc,S n){
    uint64_t carry=0; S k; for(k=0;k<n;k++){carry+=acc[k]+pz[k];pz[k]=(digit)(carry&M);carry>>=SH;}
    for(;carry;k++){carry+=pz[k];pz[k]=(digit)(carry&M);carry>>=SH;} }
NI void sq_tiles(digit*z,const digit*a,S n){
    memset(z,0,2*n*sizeof(digit));
    for(S j=0;j<n;j+=COLS){ S cols=MIN(n-j,COLS); digit bb[COLS]; memcpy(bb,a+j,cols*4); memset(bb+cols,0,(COLS-cols)*4);
        for(S i=0;i<n;i+=ROWS){ S rows=MIN(n-i,ROWS); uint64_t acc[ROWS+COLS]={0};
            for(S r=0;r<rows;r++){uint64_t f=a[i+r]; for(int c=0;c<COLS;c++)acc[r+c]+=f*bb[c];}
            addtile(z+i+j,acc,rows+cols-1);} } }
/* symmetric: rows of 7 with doubled factor */
NI void sq_sym7(digit*z,const digit*a,S n){
    enum{R=7}; memset(z,0,2*n*sizeof(digit));
    for(S i=0;i<n;i+=R){ S rows=MIN(n-i,R); 
        uint64_t d[2*R]={0};
        for(S r=0;r<rows;r++){uint64_t f=a[i+r]; d[2*r]+=f*f; f*=2; for(S c=r+1;c<rows;c++)d[r+c]+=f*a[i+c];}
        addtile(z+2*i,d,2*rows-1);
        for(S j=i+R;j<n;j+=COLS){ S cols=MIN(n-j,COLS); digit bb[COLS]; memcpy(bb,a+j,cols*4); memset(bb+cols,0,(COLS-cols)*4);
            uint64_t acc[R+COLS]={0};
            for(int r=0;r<R;r++){uint64_t f=(uint64_t)a[i+r]*2; for(int c=0;c<COLS;c++)acc[r+c]+=(uint64_t)(uint32_t)f*bb[c];}
            addtile(z+i+j,acc,R+cols-1);} } }
/* symmetric: row blocks of 15, doubling while carrying */
static inline void addtile2(digit*pz,const uint64_t*acc,S n){
    uint64_t carry=0; S k; for(k=0;k<n;k++){carry+=2*(acc[k]&M)+pz[k];pz[k]=(digit)(carry&M);carry=(carry>>SH)+2*(acc[k]>>SH);}
    for(;carry;k++){carry+=pz[k];pz[k]=(digit)(carry&M);carry>>=SH;} }
NI void sq_sym15(digit*z,const digit*a,S n){
    memset(z,0,2*n*sizeof(digit));
    for(S i=0;i<n;i+=ROWS){ S rows=MIN(n-i,ROWS);
        uint64_t d[2*ROWS]={0}; digit bb[COLS]={0}; memcpy(bb,a+i,rows*4);
        { uint64_t acc[ROWS+COLS]={0}; for(S r=0;r<rows;r++){uint64_t f=bb[r]; for(int c=0;c<COLS;c++)acc[r+c]+=f*bb[c];} addtile(z+2*i,acc,2*rows-1); }
        for(S j=i+ROWS;j<n;j+=COLS){ S cols=MIN(n-j,COLS); memcpy(bb,a+j,cols*4); memset(bb+cols,0,(COLS-cols)*4);
            uint64_t acc[ROWS+COLS]={0};
            for(int r=0;r<ROWS;r++){uint64_t f=a[i+r]; for(int c=0;c<COLS;c++)acc[r+c]+=f*bb[c];}
            addtile2(z+i+j,acc,ROWS+cols-1);} } }
/* same with a triangular scalar diagonal */
NI void sq_sym15t(digit*z,const digit*a,S n){
    memset(z,0,2*n*sizeof(digit));
    for(S i=0;i<n;i+=ROWS){ S rows=MIN(n-i,ROWS); digit bb[COLS];
        for(S r=0;r<rows;r++){ digit*pz=z+2*(i+r); twodigits f=a[i+r],carry=*pz+f*f; *pz++=(digit)(carry&M);carry>>=SH; f<<=1;
            for(S c=r+1;c<rows;c++){carry+=*pz+a[i+c]*f;*pz++=(digit)(carry&M);carry>>=SH;}
            for(;carry;){carry+=*pz;*pz++=(digit)(carry&M);carry>>=SH;} }
        for(S j=i+ROWS;j<n;j+=COLS){ S cols=MIN(n-j,COLS); memcpy(bb,a+j,cols*4); memset(bb+cols,0,(COLS-cols)*4);
            uint64_t acc[ROWS+COLS]={0};
            for(int r=0;r<ROWS;r++){uint64_t f=a[i+r]; for(int c=0;c<COLS;c++)acc[r+c]+=f*bb[c];}
            addtile2(z+i+j,acc,ROWS+cols-1);} } }
/* one scalar row of the square: a[i]^2 and 2*a[i]*a[i+1:e] */
static inline void sqrow(digit*z,const digit*a,S i,S e){
    twodigits f=a[i]; digit*pz=z+2*i; const digit*pa=a+i+1,*pe=a+e; twodigits carry=*pz+f*f;
    *pz++=(digit)(carry&M);carry>>=SH; f<<=1;
    while(pa<pe){carry+=*pz+*pa++*f;*pz++=(digit)(carry&M);carry>>=SH;}
    while(carry){carry+=*pz;*pz++=(digit)(carry&M);carry>>=SH;} }
#define HYB(NAME,R,DBL,CC) \
NI void NAME(digit*z,const digit*a,S n){ \
    memset(z,0,2*n*sizeof(digit)); S i=0; \
    for(;n-i>=R+CC;i+=R){ S e=i+R+(n-i-R)%CC; \
        for(S r=i;r<i+R;r++)sqrow(z,a,r,e); \
        for(S j=e;j<n;j+=CC){ uint64_t acc[R+CC]={0}; const digit*b=a+j; \
            for(int r=0;r<R;r++){uint32_t f=a[i+r]*(DBL?2u:1u); for(int c=0;c<CC;c++)acc[r+c]+=(uint64_t)f*b[c];} \
            if(DBL)addtile(z+i+j,acc,R+CC-1);else addtile2(z+i+j,acc,R+CC-1);} } \
    for(;i<n;i++)sqrow(z,a,i,n); }
HYB(hyb15,15,0,16)
HYB(hyb7,7,1,16)
HYB(hyb7c8,7,1,8)
HYB(hyb15c8,15,0,8)
typedef void(*F)(digit*,const digit*,S);
static double now(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1e9+t.tv_nsec;}
int main(void){
    struct{const char*n;F f;}v[]={{"old",sq_old},{"tiles",sq_tiles},{"sym15t",sq_sym15t},{"hyb15",hyb15},{"hyb7",hyb7},{"hyb7c8",hyb7c8},{"hyb15c8",hyb15c8}}; int V=7;
    S sz[]={4,8,10,12,14,16,20,24,30,33,40,50,64,70,90,100,120,140}; static digit a[200],z[400],w[400];
    for(int t=0;t<20000;t++){S n=1+rand()%150; for(S i=0;i<n;i++)a[i]=t%3?((unsigned)rand()&M):M; if(t%5==0)for(S i=0;i<n/2;i++)a[rand()%n]=t&1?0:M; sq_old(z,a,n); for(int k=1;k<V;k++){memset(w,0xff,sizeof w);v[k].f(w,a,n); if(memcmp(z,w,2*n*4)){printf("WRONG %s n=%d\n",v[k].n,(int)n);return 1;}}}
    for(int i=0;i<200;i++)a[i]=(unsigned)rand()&M;
    printf("%6s","n");for(int k=0;k<V;k++)printf("%9s",v[k].n);puts("   (ns; then speed vs old)");
    for(int s=0;s<18;s++){S n=sz[s];double b[8]; for(int k=0;k<V;k++){b[k]=1e18; int it=300000/(n*n)+10; for(int r=0;r<40;r++){double t=now();for(int i=0;i<it;i++){v[k].f(z,a,n);__asm__ volatile(""::: "memory");}t=(now()-t)/it;if(t<b[k])b[k]=t;}}
        printf("%6d",(int)n);for(int k=0;k<V;k++)printf("%9.1f",b[k]);printf("  |");for(int k=1;k<V;k++)printf("%6.2f",b[0]/b[k]);puts("");}
}
